"""GTK desktop access to the Engineering Playbook and its tools."""

from dataclasses import dataclass
from functools import cached_property
from hashlib import sha256
import json
import stat
import os
from pathlib import Path
import subprocess
import sys

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Adw, Gio, GLib, Gtk, Pango, WebKit

from domain.workspace import Tab, Workspace, review_card
from urls import configured_origin, parse_address, split_uri, web_origin


APP_ID = "org.canonflow.EngineeringPlaybook"
DEFAULTS = Workspace()


def user_dir(variable, fallback):
    return Path(os.environ.get(variable, str(Path.home() / fallback)))


def browser_session():
    data = user_dir("XDG_DATA_HOME", ".local/share") / "canonflow/engineering-desktop/profile"
    cache = user_dir("XDG_CACHE_HOME", ".cache") / "canonflow/engineering-desktop"
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    session = WebKit.NetworkSession.new(str(data), str(cache))
    session.get_cookie_manager().set_persistent_storage(
        str(data / "cookies.sqlite"), WebKit.CookiePersistentStorage.SQLITE
    )
    return session


@dataclass(frozen=True)
class Settings:
    workspace: Workspace
    assay_evidence: Path | None
    assay_estate_receipt: Path | None = None
    assay_playground_receipt: Path | None = None
    review_queue: Path | None = None


def load_settings():
    file = user_dir("XDG_CONFIG_HOME", ".config") / "canonflow/engineering-desktop/settings.json"
    data = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if not isinstance(data, dict):
        raise ValueError("Desktop settings require a JSON object.")

    def location(key):
        return configured_origin(data.get(key, getattr(DEFAULTS, key)), key)

    def local_path(key):
        raw = data.get(key)
        if raw is None:
            return None
        if not isinstance(raw, str) or not Path(raw).expanduser().is_absolute():
            raise ValueError(f"{key} requires an absolute local path.")
        path = Path(raw).expanduser()
        return path if key == "review_queue" else path.resolve()

    def local_html(key):
        path = local_path(key)
        if path is None:
            return None
        if path.suffix.lower() != ".html":
            raise ValueError(f"{key} requires a local HTML file.")
        return path.as_uri()

    aliases = data.get("forgejo_aliases", list(DEFAULTS.forgejo_aliases))
    if not isinstance(aliases, list):
        raise ValueError("forgejo_aliases requires a list of origins.")
    sites = {key: location(key) for key in ("forgejo", "multica", "hallmark", "workstream")}
    if len(set(sites.values())) != len(sites):
        raise ValueError("Each tool requires its own origin.")
    alternate = tuple(configured_origin(value, "forgejo_aliases") for value in aliases)
    if set(alternate).intersection(value for key, value in sites.items() if key != "forgejo"):
        raise ValueError("A Forgejo alias overlaps another tool.")
    return Settings(
        Workspace(
            **sites,
            forgejo_aliases=alternate,
            archify=local_html("archify_html"),
            assay_archify=local_html("assay_archify_html"),
            vera=local_html("vera_html"),
        ),
        local_path("assay_evidence"),
        local_path("assay_estate_receipt"),
        local_path("assay_playground_receipt"),
        local_path("review_queue"),
    )


def current_review(settings):
    directory = settings.review_queue
    if directory is None:
        return None
    try:
        if directory.resolve() != directory:
            return None
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            return None
        path = directory / "state.json"
        if not stat.S_ISREG(path.lstat().st_mode):
            return None
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            raw = stream.read(1048577)
        if len(raw) > 1048576:
            return None
        data = json.loads(raw.decode())
        if not isinstance(data, dict) or set(data) != {"version", "events", "view", "sha256"}:
            return None
        def encode(value):
            return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
        if type(data["version"]) is not int or data["version"] != 1 or encode(data) != raw:
            return None
        digest = data.pop("sha256")
        if sha256(encode(data)).hexdigest() != digest:
            return None
        if not isinstance(data["events"], list) or not isinstance(data["view"], dict):
            return None
        if len(data["events"]) != data["view"].get("sequence"):
            return None
        return review_card(settings.workspace, data["view"])
    except (OSError, ValueError, RecursionError):
        return None


def label(text, style=None):
    widget = Gtk.Label(label=text, xalign=0, wrap=True, selectable=True)
    widget.set_max_width_chars(80)
    if style:
        widget.add_css_class(style)
    return widget


def icon_button(icon, tooltip, handler):
    button = Gtk.Button(icon_name=icon, tooltip_text=tooltip)
    button.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
    button.connect("clicked", handler)
    return button


class DesktopWindow(Adw.ApplicationWindow):
    def __init__(self, application, settings, session):
        super().__init__(application=application, title="Engineering Playbook", default_width=1230, default_height=790)
        self.settings = settings
        self.workspace = settings.workspace
        self.session = session
        self.views = {}
        self.panes = {}
        self.last_uri = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        header = Adw.HeaderBar()
        self.title = Adw.WindowTitle(title="Engineering Playbook", subtitle="CanonFlow Engineering")
        header.set_title_widget(self.title)
        self.back = icon_button("go-previous-symbolic", "Back", lambda _: self.navigate_history("back"))
        self.forward = icon_button("go-next-symbolic", "Forward", lambda _: self.navigate_history("forward"))
        header.pack_start(self.back)
        header.pack_start(self.forward)
        header.pack_start(icon_button("view-refresh-symbolic", "Refresh", lambda _: self.refresh()))
        header.pack_start(icon_button("go-home-symbolic", "Tool home", lambda _: self.go_home()))
        self.external = icon_button("web-browser-symbolic", "Open tool in browser", lambda _: self.open_in_browser())
        header.pack_end(self.external)
        header.pack_end(icon_button("weather-clear-night-symbolic", "Toggle dark appearance", self.toggle_theme))
        root.append(header)

        body = Gtk.Box(hexpand=True, vexpand=True)
        self.stack = Gtk.Stack(hexpand=True, vexpand=True)
        sidebar = Gtk.StackSidebar(stack=self.stack)
        sidebar.set_size_request(155, -1)
        body.append(sidebar)
        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        body.append(self.stack)
        root.append(body)

        self.status = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.status.set_margin_start(12)
        self.status.set_margin_end(12)
        self.status.set_margin_top(4)
        self.status.set_margin_bottom(5)
        self.status.add_css_class("dim-label")
        root.append(self.status)
        self.set_content(root)

        for tab in Tab:
            self.add_pane(tab)
        self.stack.connect("notify::visible-child-name", lambda *_: self.activate_tab())
        self.activate_tab()
        self.bind_key("refresh", self.refresh, "<Primary>r")
        self.bind_key("back", lambda: self.navigate_history("back"), "<Alt>Left")
        self.bind_key("forward", lambda: self.navigate_history("forward"), "<Alt>Right")
        for index, tab in enumerate(Tab, 1):
            self.bind_key(f"tab{index}", lambda choice=tab: self.select(choice), f"<Primary>{index}")

    @property
    def selected(self):
        return Tab(self.stack.get_visible_child_name())

    def bind_key(self, action_name, callback, accelerator):
        action = Gio.SimpleAction.new(action_name, None)
        action.connect("activate", lambda *_: callback())
        self.add_action(action)
        self.get_application().set_accels_for_action(f"win.{action_name}", [accelerator])

    def command_button(self, text, tab, uri=None):
        button = Gtk.Button(label=text)
        button.connect("clicked", lambda _: self.select(tab, uri))
        return button

    def add_pane(self, tab):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        holder = Gtk.Stack(hexpand=True, vexpand=True)
        base = self.workspace
        archify_actions = []
        if base.archify:
            archify_actions.append(("Hallmark map", tab, base.archify))
        if base.assay_archify:
            archify_actions.append(("Assay Estate map", tab, base.assay_archify))
        archify_actions.append(("Architecture evidence", Tab.FORGEJO, f"{base.forgejo}/arun/engineering-playbook/issues/4"))
        actions = {
            Tab.HALLMARK: (
                ("Kanban", tab, f"{base.hallmark}/kanban.html"),
                ("Gantt", tab, f"{base.hallmark}/gantt.html"),
                ("Release qualification", Tab.FORGEJO, f"{base.forgejo}/arun/hallmark/issues/1"),
            ),
            Tab.ARCHIFY: tuple(archify_actions),
            Tab.ACTIONS: (
                ("Playbook runs", tab, f"{base.forgejo}/arun/engineering-playbook/actions"),
                ("Hallmark runs", tab, f"{base.forgejo}/arun/hallmark/actions"),
            ),
        }
        if tab in actions:
            shortcuts = Gtk.Box(spacing=7, margin_start=10, margin_end=10, margin_top=7, margin_bottom=7)
            for title, target, uri in actions[tab]:
                shortcuts.append(self.command_button(title, target, uri))
            page.append(shortcuts)
            page.append(Gtk.Separator())

        overview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=32, margin_bottom=32,
                           margin_start=32, margin_end=32, halign=Gtk.Align.START)
        overview.append(label(tab.value, "title-1"))
        description = {
            Tab.PLAYBOOK: "Start with a Forgejo issue, hand it off in Multica, and review the checks on the PR.",
            Tab.ASSAY: "Language-specific evidence from the exact scope checked by each producer.",
            Tab.ARCHIFY: "Set archify_html in the desktop settings to open a local source-backed diagram.",
            Tab.WORKSTREAM: "Open the board for a local project with workstream serve . --port 3210.",
            Tab.VERA: "Set vera_html to the local Workflow Studio, an interactive design prototype.",
        }.get(tab, "Refresh to load this local tool.")
        overview.append(label(description))
        if tab == Tab.PLAYBOOK and self.settings.review_queue:
            overview.set_halign(Gtk.Align.FILL)
            self.review_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            self.review_box.add_css_class("card")
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                            margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
            self.review_box.append(panel)
            panel.append(label("Local review  ·  Advisory snapshot", "heading"))
            self.review_title = label("", "title-2")
            self.review_detail = label("")
            self.review_revision = label("", "monospace")
            attributes = Pango.AttrList()
            attributes.insert(Pango.attr_insert_hyphens_new(False))
            self.review_revision.set_attributes(attributes)
            self.review_detail.set_attributes(attributes)
            self.review_revision.set_wrap_mode(Pango.WrapMode.CHAR)
            self.review_detail.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            self.review_next = label("")
            for widget in (self.review_title, self.review_detail, self.review_revision, self.review_next):
                panel.append(widget)
            self.review_links = Gtk.Box(spacing=8)
            for name, target, field in (("Issue", Tab.FORGEJO, "issue"),
                                        ("Pull request", Tab.FORGEJO, "pull"),
                                        ("Brief", Tab.MULTICA, "brief")):
                button = Gtk.Button(label=name)
                button.set_size_request(-1, 44)
                button.connect("clicked", lambda _, t=target, f=field: self.open_review_source(t, f))
                self.review_links.append(button)
            panel.append(self.review_links)
            overview.append(self.review_box)
        if tab == Tab.PLAYBOOK:
            links = Gtk.Box(spacing=8)
            for caption, tool in (("Forgejo issues", Tab.FORGEJO), ("Multica", Tab.MULTICA), ("CI runs", Tab.ACTIONS)):
                links.append(self.command_button(caption, tool))
            overview.append(links)
            overview.append(self.command_button("Playbook README", tab, f"{base.forgejo}/arun/engineering-playbook"))
        if tab == Tab.ASSAY:
            self.assay_result = label("")
            overview.append(self.assay_result)
            overview.append(self.command_button("Playbook Actions", Tab.ACTIONS))
        content = overview
        if tab == Tab.PLAYBOOK and self.settings.review_queue:
            content = Adw.Clamp(maximum_size=760, child=overview)
        scroll = Gtk.ScrolledWindow(child=content, hexpand=True, vexpand=True)
        holder.add_named(scroll, "overview")
        page.append(holder)
        self.panes[tab] = holder
        self.stack.add_titled(page, tab.value, tab.value)

    def refresh_review(self):
        item = current_review(self.settings)
        self.review_title.set_text(item.title if item else "Review unavailable")
        self.review_detail.set_text(item.detail if item else "Check review_queue and the local status file.")
        self.review_revision.set_text(item.revision if item else "")
        self.review_next.set_text(item.instruction if item else "Run the Playbook status check, then refresh.")
        self.review_links.set_visible(item is not None)
        self.shown_review = item

    def open_review_source(self, tab, field):
        item = current_review(self.settings)
        if item is None or item != self.shown_review:
            self.refresh_review()
            self.status.set_text("Review changed. Check the latest details before opening a source.")
            return
        self.select(tab, getattr(item, field))

    def assay_summary(self):
        lines = []
        directory = self.settings.assay_evidence
        if directory is None:
            lines.append("Set assay_evidence to a local Playbook verification directory.")
        else:
            try:
                with (directory / "python-assay.json").open(encoding="utf-8") as stream:
                    report = json.loads(stream.read(65537))
                if not isinstance(report, dict) or report.get("schemaVersion") != "python-assay/v0.1":
                    lines.append("The selected directory has no supported PythonAssay receipt.")
                else:
                    revision = (directory / "source-head.txt").read_text(encoding="utf-8").strip()
                    lines.append(
                        f"PythonAssay  ·  {report['verdict']}\nCommit {revision[:12]}  ·  "
                        f"{report['scannedFiles']} files\n{report['root']}"
                    )
            except (OSError, ValueError, KeyError):
                lines.append("The selected PythonAssay evidence could not be read.")

        estate_file = self.settings.assay_estate_receipt
        if estate_file and estate_file.is_file():
            try:
                with estate_file.open(encoding="utf-8") as stream:
                    estate = json.loads(stream.read(262145))
                if isinstance(estate, dict) and estate.get("schemaVersion") == "canonflow.assay.estate-audit/v1":
                    summary = estate.get("summary", {})
                    depths = summary.get("byDepth", {})
                    lines.append(
                        f"CanonFlow-Assay Estate  ·  {estate.get('verdict')}  ·  "
                        f"{summary.get('fourStateCompliantRepositories')}/{summary.get('totalRepositories')} 4-state compliant\n"
                        f"Depths: L4={depths.get('L4', 0)} · L3={depths.get('L3', 0)} · "
                        f"L2={depths.get('L2', 0)} · L1={depths.get('L1', 0)}"
                    )
            except (OSError, ValueError, KeyError):
                lines.append("The selected Assay estate receipt could not be read.")

        pg_file = self.settings.assay_playground_receipt
        if pg_file and pg_file.is_file():
            try:
                with pg_file.open(encoding="utf-8") as stream:
                    pg = json.loads(stream.read(262145))
                if isinstance(pg, dict) and pg.get("schemaVersion") == "canonflow.assay.playground-estate-receipt/v1":
                    lines.append(
                        f"Assay Playgrounds (CS/FS Reference)  ·  {pg.get('verdict')}  ·  "
                        f"{pg.get('repositoriesWithPlaygrounds')}/{pg.get('totalActiveRepositories')} active repos equipped\n"
                        f"Live portfolio runners verified: {pg.get('liveExecutedPortfolioPlaygrounds')}/10"
                    )
            except (OSError, ValueError, KeyError):
                lines.append("The selected Assay playground receipt could not be read.")
        return "\n\n".join(lines)

    def select(self, tab, uri=None):
        if uri:
            self.load(tab, uri)
        self.stack.set_visible_child_name(tab.value)

    def activate_tab(self):
        tab = self.selected
        self.status.set_text("")
        if tab == Tab.PLAYBOOK and self.settings.review_queue:
            self.refresh_review()
        if tab == Tab.ASSAY:
            self.assay_result.set_text(self.assay_summary())
        uri = self.last_uri.get(tab) or self.workspace.home(tab)
        if tab not in self.views and uri:
            self.load(tab, uri)
        self.update_header()

    def webview(self, tab):
        if tab not in self.views:
            if self.session is None:
                self.session = browser_session()
            view = WebKit.WebView(network_session=self.session)
            view.set_hexpand(True)
            view.set_vexpand(True)
            view.connect("decide-policy", self.decide_policy, tab)
            view.connect("load-changed", self.load_changed, tab)
            view.connect("load-failed", self.load_failed, tab)
            self.panes[tab].add_named(view, "web")
            self.views[tab] = view
        return self.views[tab]

    def load(self, tab, uri):
        target = self.workspace.route(tab, parse_address(uri))
        if target is None:
            self.status.set_text("This destination is outside the configured workspace.")
            return
        self.last_uri[target.tab] = target.uri
        if not self.webkit_available:
            self.panes[target.tab].set_visible_child_name("overview")
            self.status.set_text("Embedded views require this app’s Ubuntu WebKit sandbox setup.")
            self.update_header()
            return
        view = self.webview(target.tab)
        self.panes[target.tab].set_visible_child_name("web")
        view.load_uri(target.uri)

    @cached_property
    def webkit_available(self):
        restriction = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
        try:
            if not restriction.is_file() or restriction.read_text().strip() != "1":
                return True
            probe = subprocess.run(
                ["/usr/bin/bwrap", "--unshare-user", "--ro-bind", "/", "/", "/usr/bin/true"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=4,
            )
            return probe.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def open_in_browser(self):
        if uri := self.last_uri.get(self.selected):
            try:
                Gio.AppInfo.launch_default_for_uri(uri, None)
            except GLib.Error:
                self.status.set_text("The default browser could not open this tool.")

    def decide_policy(self, _view, decision, decision_type, tab):
        navigation = WebKit.PolicyDecisionType.NAVIGATION_ACTION
        if decision_type not in (navigation, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        requested = decision.get_navigation_action().get_request()
        uri = requested.get_uri()
        if uri == "about:blank" and decision_type == navigation:
            return False
        allowed = self.workspace.route(tab, parse_address(uri)) if uri else None
        if allowed and allowed.tab == tab and allowed.uri == uri and decision_type == navigation:
            return False
        decision.ignore()
        if allowed is None:
            if self.selected == tab:
                self.status.set_text("This link opens outside the configured workspace.")
        elif requested.get_http_method() in (None, "GET"):
            GLib.idle_add(self.select, allowed.tab, allowed.uri)
        elif self.selected == tab:
            self.status.set_text("Submit this form from the tool that owns it.")
        return True

    def load_changed(self, view, event, tab):
        if event == WebKit.LoadEvent.COMMITTED:
            self.last_uri[tab] = view.get_uri() or self.last_uri[tab]
        if tab == self.selected:
            self.update_header()

    def load_failed(self, _view, _event, _uri, failure, tab):
        if failure.matches(WebKit.NetworkError.quark(), WebKit.NetworkError.CANCELLED):
            return False
        self.panes[tab].set_visible_child_name("overview")
        if tab == self.selected:
            self.status.set_text(f"{tab} could not be opened. Check its local endpoint or file, then refresh.")
        return True

    def navigate_history(self, direction):
        view = self.views.get(self.selected)
        if view:
            if direction == "back" and view.can_go_back():
                view.go_back()
            elif direction == "forward" and view.can_go_forward():
                view.go_forward()

    def go_home(self):
        tab = self.selected
        if tab == Tab.PLAYBOOK and self.settings.review_queue:
            self.refresh_review()
        self.status.set_text("")
        if uri := self.workspace.home(tab):
            self.load(tab, uri)
        else:
            self.panes[tab].set_visible_child_name("overview")
        self.update_header()

    def refresh(self):
        tab = self.selected
        self.status.set_text("")
        if tab == Tab.PLAYBOOK and self.settings.review_queue:
            self.refresh_review()
        if tab == Tab.ASSAY:
            self.assay_result.set_text(self.assay_summary())
        elif uri := self.last_uri.get(tab) or self.workspace.home(tab):
            self.load(tab, uri)

    def update_header(self):
        tab = self.selected
        showing_web = self.panes[tab].get_visible_child_name() == "web"
        view = self.views.get(tab) if showing_web else None
        uri = self.last_uri.get(tab) if showing_web else None
        subtitle = web_origin(split_uri(uri)) if uri else None
        self.title.set_subtitle(f"{tab.value}  ·  {subtitle}" if subtitle else tab.value)
        self.external.set_visible(tab in self.last_uri and not self.webkit_available)
        self.back.set_sensitive(bool(view and view.can_go_back()))
        self.forward.set_sensitive(bool(view and view.can_go_forward()))

    def toggle_theme(self, _button):
        manager = Adw.StyleManager.get_default()
        manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT if manager.get_dark() else Adw.ColorScheme.FORCE_DARK)


class DesktopApp(Adw.Application):
    def __init__(self, settings, session=None):
        super().__init__(application_id=APP_ID)
        self.settings = settings
        self.session = session

    def do_activate(self):
        window = self.get_active_window()
        if window is None:
            window = DesktopWindow(self, self.settings, self.session)
        window.present()


if __name__ == "__main__":
    try:
        settings = load_settings()
        exit_code = DesktopApp(settings).run(sys.argv)
    except (OSError, ValueError) as error:
        print(f"Engineering Playbook Desktop: {error}", file=sys.stderr)
        exit_code = 1
    raise SystemExit(exit_code)

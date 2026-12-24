# Engineering Playbook Desktop

Use one window for the CanonFlow workflow. The Playbook owns this desktop
companion. It uses GTK 4, libadwaita and the operating system's WebKit engine.
On Ubuntu 24.04 the desktop uses the system Python 3.12 and its PyGObject
bindings. The Playbook CLI and CI retain their Python 3.14.7 pin.

## Open the app

Install the Ubuntu packages python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1 and
gir1.2-webkit-6.0 if they are absent. From the repository root, install the
launcher for your user and open **Engineering Playbook** from the app menu.

    /usr/bin/python3 apps/desktop/install.py

For a source checkout, run the app directly.

    /usr/bin/python3 apps/desktop/app.py

Ubuntu 24.04 systems with restricted user namespaces use the packaged
launcher for embedded views. The package installs a root-owned copy of the app
and an AppArmor profile attached to its launcher alone.

    bash apps/desktop/ubuntu/build-package.sh /tmp/engineering-playbook-desktop.deb
    sudo apt install /tmp/engineering-playbook-desktop.deb

When the sandbox is unavailable, the tab keeps its local guidance and offers
an explicit **Open tool in browser** button.

Each tool keeps its view when you select another tab. Use Ctrl+1 through Ctrl+9
to select tabs, Ctrl+R to refresh, and Alt+Left or Alt+Right for history. The
moon button switches between dark and light appearance. Sign in to Forgejo and
Multica within the app once. The desktop stores its WebKit profile locally.

| Tab | Content |
|---|---|
| Playbook | Start links and access to the repository README |
| Forgejo | Issues, PRs and reviews |
| Multica | The CanonFlow Engineering workspace |
| Actions | Playbook and Hallmark CI runs |
| Assay | A selected local PythonAssay receipt and a link to CI |
| Archify | A local interactive architecture map and its Forgejo review |
| Hallmark | Kanban, Gantt and release qualification |
| Workstream | The loopback board for a local approval ledger |
| VERA | The local Workflow Studio prototype |

## Point it at your tools

Save the following settings as
~/.config/canonflow/engineering-desktop/settings.json. Use absolute paths to
the local artifacts you want to display. Omit optional artifact paths to show
the tab's guidance. The app reads the settings on launch.

    {
      "forgejo": "http://localhost:3000",
      "forgejo_aliases": ["http://127.0.0.1:3000"],
      "multica": "http://localhost:3002",
      "hallmark": "http://localhost:3001",
      "workstream": "http://127.0.0.1:3210",
      "archify_html": "/path/to/hallmark-architecture.html",
      "vera_html": "/path/to/VERA-Workflow-Studio.html",
      "assay_evidence": "/path/to/playbook-verification"
    }

The Assay directory contains python-assay.json and source-head.txt from a
Playbook verifier run. Add Forgejo's advertised origin to forgejo_aliases
when another service links to that address. The desktop routes links to the
configured Forgejo origin and selects the matching tool tab.

Start each service with its usual local command. For Workstream, run
workstream serve . --port 3210 from an initialized ledger. An unavailable site
shows its tab's guidance and can be retried with Refresh. The VERA tab opens
the prototype HTML and its local design workflow.

Forgejo Actions compiles the desktop Python, type-checks and tests the routing
rules, and runs the pinned PythonAssay producer over apps/desktop/domain. The
GTK and WebKit integration can be exercised on an Ubuntu desktop.

## Show a local review

Add the optional setting `"review_queue": "/absolute/private/path/issue-12"` to the settings object.
Use the directory from the [local review procedure](../../COORDINATION.md).
Open Playbook or select Refresh to read the latest local snapshot.
The card shows the candidate, worker, decision, blocker and next action.
Issue, Pull request and Brief use the configured service origins.
Check that those origins refer to the same workspace as the queue.
If the snapshot changes before you open a link, check the refreshed card first.
Use the CLI to verify evidence. The desktop does not dispatch work or grant approval.

The card follows CanonFlow Design revision `3b1c3d10363a46cbb3c717f3bf798c4f608d1631`.
It uses native light and dark surfaces, text labels, keyboard focus and a selectable monospace revision.

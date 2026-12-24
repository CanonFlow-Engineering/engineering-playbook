import unittest

from domain.workspace import Destination, Tab, Workspace, review_card
from urls import configured_origin, parse_address


class WorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Workspace(
            forgejo_aliases=("http://192.168.1.35:3000",),
            archify="file:///tmp/review%20packet.html",
            assay_archify="file:///tmp/assay-architecture.html",
            vera="file:///tmp/vera-studio.html",
        )

    def test_review_uses_local_ids_and_separates_reporting_from_acceptance(self) -> None:
        view: dict[str, object] = dict(repository="arun/example", revision="a"*40, issue=12, pull=17,
                                      card="CFE-42", request="b"*32, generation=1, sequence=3,
                                      state="reported", reviewer="kimi", worker="reader",
                                      verdict="Pass", decision="review-12", profile="change")
        card = review_card(self.workspace, view)
        assert card is not None
        self.assertEqual(card.issue, "http://localhost:3000/arun/example/issues/12")
        self.assertEqual(card.pull, "http://localhost:3000/arun/example/pulls/17")
        self.assertEqual(card.brief, "http://localhost:3002/canonflow-engineering/issues/CFE-42")
        self.assertIn("Verify", card.instruction)
        self.assertNotEqual(card, review_card(self.workspace, dict(view, request="c"*32)))
        for phase, blocker, verdict, expected in (
            ("blocked", "evidence", None, "Blocked"), ("conflict", None, None, "Conflicting"),
            ("reported", None, "ToolFailure", "ToolFailure"), ("dispatched", None, None, "Assigned"),
        ):
            item = review_card(self.workspace, dict(view, state=phase, blocker=blocker, verdict=verdict))
            assert item is not None
            self.assertIn(expected, item.title)
        for key, value in (("card", "CFE-1/.."), ("repository", "../repo"), ("pull", True),
                           ("worker", "x\n"), ("state", "conflict"), ("decision", "user:secret"),
                           ("verdict", "accepted"), ("issue", -1), ("request", []), ("state", {})):
            self.assertIsNone(review_card(self.workspace, dict(view, **{key: value})))

    def route(self, tab: Tab, uri: str) -> Destination | None:
        return self.workspace.route(tab, parse_address(uri))

    def test_forgejo_pr_from_multica_stays_inside_the_app(self) -> None:
        path = "/arun/engineering-playbook/pulls/5?view=files#checks"
        self.assertEqual(
            self.route(Tab.MULTICA, f"http://192.168.1.35:3000{path}"),
            Destination(Tab.FORGEJO, f"http://localhost:3000{path}"),
        )

    def test_actions_login_stays_in_the_actions_tab(self) -> None:
        uri = "http://localhost:3000/user/login?redirect_to=%2Farun%2Fhallmark%2Factions"
        self.assertEqual(self.route(Tab.ACTIONS, uri), Destination(Tab.ACTIONS, uri))

    def test_different_tool_links_select_its_fixed_tab(self) -> None:
        uri = "http://localhost:3002/canonflow-engineering/issues/CFE-2"
        self.assertEqual(self.route(Tab.FORGEJO, uri), Destination(Tab.MULTICA, uri))
        uri = "http://localhost:3000/arun/hallmark/actions/runs/2"
        self.assertEqual(self.route(Tab.HALLMARK, uri), Destination(Tab.ACTIONS, uri))

    def test_external_unconfigured_and_malformed_origins_are_rejected(self) -> None:
        for uri in (
            "https://example.com/",
            "http://localhost:3003/",
            "http://arun:password@localhost:3000/",
            "http://localhost:not-a-port/",
            "http://localhost:300\n0/arun",
            "javascript:location.href",
        ):
            with self.subTest(uri=uri):
                self.assertIsNone(self.route(Tab.FORGEJO, uri))

    def test_local_viewers_open_only_the_configured_files(self) -> None:
        uri = "file:///tmp/review%20packet.html#components"
        self.assertEqual(self.route(Tab.HALLMARK, uri), Destination(Tab.ARCHIFY, uri))
        assay_uri = "file:///tmp/assay-architecture.html"
        self.assertEqual(self.route(Tab.ASSAY, assay_uri), Destination(Tab.ARCHIFY, assay_uri))
        self.assertIsNone(self.route(Tab.ARCHIFY, "file:///tmp/another-file.html"))

    def test_configured_origins_are_normalized_and_validate_input(self) -> None:
        self.assertEqual(configured_origin("HTTP://LOCALHOST:3000/", "forgejo"), "http://localhost:3000")
        for value in ("file:///tmp/report.html", "http://localhost:3000/path", "http://localhost:3000/?key=value", 3000):
            with self.subTest(value=value), self.assertRaises(ValueError):
                configured_origin(value, "forgejo")

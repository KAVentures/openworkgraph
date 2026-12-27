"""HubSpot records, Zendesk tickets and ServiceNow records as observed business-resource references."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from shared.core.browser_privacy import minimize_known_resource_path
from shared.core.resource_references import normalize_resource_reference, resource_reference_from_url


def _contains_identifier(identifier: str, blob: str) -> bool:
    """True when ``identifier`` occurs as a whole token, not inside timestamps or hex tokens."""
    return re.search(rf"(?<![0-9A-Za-z]){re.escape(identifier)}(?![0-9A-Za-z])", blob) is not None

ROOT = Path(__file__).resolve().parents[1]
SYS_ID = "0123456789abcdef0123456789abcdef"

ACCEPTED = {
    "https://app.hubspot.com/contacts/1234567/record/0-1/987654321": ("hubspot", "record", "1234567:0-1:987654321"),
    "https://app.hubspot.com/contacts/1234567/record/2-445566/42/view/1": ("hubspot", "record", "1234567:2-445566:42"),
    "https://app-eu1.hubspot.com/contacts/1234567/contact/987654321/": ("hubspot", "record", "1234567:0-1:987654321"),
    "https://app.hubspot.com/contacts/1234567/deal/55?tab=SECRET": ("hubspot", "record", "1234567:0-3:55"),
    "https://acme.zendesk.com/agent/tickets/4521#SECRET": ("zendesk", "ticket", "ticket:4521"),
    f"https://acme.service-now.com/now/sow/record/incident/{SYS_ID.upper()}": ("servicenow", "record", f"incident:{SYS_ID}"),
    f"https://acme.service-now.com/now/workspace/agent/record/sc_req_item/{SYS_ID}/params/x": (
        "servicenow", "record", f"sc_req_item:{SYS_ID}"),
    "https://www.notion.so/acme/Q4-Pricing-Plan-0123456789abcdef0123456789abcdef?pvs=4": (
        "notion", "page", "page:0123456789abcdef0123456789abcdef"),
    "https://www.notion.so/0123456789abcdef0123456789abcdef": ("notion", "page", "page:0123456789abcdef0123456789abcdef"),
    "https://app.asana.com/0/1201234567890/1209876543210/f": ("asana", "task", "task:1209876543210"),
    "https://app.asana.com/1/111/project/222/task/333": ("asana", "task", "task:333"),
    "https://outlook.office.com/mail/inbox/id/AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ": ("outlook", "message", "message:AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ"),
    "https://outlook.office365.com/mail/deeplink/read/AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ?ItemID=SECRET": ("outlook", "message", "message:AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ"),
    "https://app.slack.com/client/T0123ABCDE/C0456FGHIJ/thread/C0456FGHIJ-1700000000.123456": (
        "slack", "channel", "channel:T0123ABCDE:C0456FGHIJ"),
    "https://acme.slack.com/archives/C0456FGHIJ/p1700000000123456?thread_ts=SECRET": (
        "slack", "message", "message:C0456FGHIJ:1700000000.123456"),
    "https://teams.microsoft.com/l/message/19%3AabcDEF0123456789%40thread.tacv2/1700000000123?tenantId=SECRET": (
        "teams", "message", "message:19:abcDEF0123456789@thread.tacv2:1700000000123"),
    "https://acme.sharepoint.com/:w:/r/sites/HR/_layouts/15/Doc.aspx?sourcedoc=%7B0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9%7D&file=Plan.docx&action=edit": ("sharepoint", "document", "document:0a1b2c3d-4e5f-6071-8293-a4b5c6d7e8f9"),
    "https://acme-my.sharepoint.com/personal/jane/_layouts/15/Doc.aspx?sourcedoc={0a1b2c3d-4e5f-6071-8293-a4b5c6d7e8f9}": ("sharepoint", "document", "document:0a1b2c3d-4e5f-6071-8293-a4b5c6d7e8f9"),
    "https://www.figma.com/design/AbCdEf1234567890/Merger-Deck?node-id=1-2": ("figma", "file", "file:AbCdEf1234567890"),
    "https://trello.com/c/AbCd1234/57-fire-jane-doe": ("trello", "card", "card:AbCd1234"),
    "https://trello.com/b/WxYz9876/acquisition": ("trello", "board", "board:WxYz9876"),
    "https://acme.freshdesk.com/a/tickets/4521": ("freshdesk", "ticket", "ticket:4521"),
    "https://acme.pipedrive.com/deal/4521": ("pipedrive", "deal", "deal:4521"),
    "https://acme.pipedrive.com/person/77": ("pipedrive", "person", "person:77"),
    "https://gitlab.com/acme/sub/app/-/merge_requests/42": ("gitlab", "merge_request", "merge_request:acme/sub/app!42"),
    "https://gitlab.com/acme/app/-/issues/7#note_1": ("gitlab", "issue", "issue:acme/app!7"),
    "https://dev.azure.com/acme/Payroll%20Core/_workitems/edit/4521": ("azure_devops", "work_item", "work_item:acme!4521"),
    "https://dev.azure.com/acme/Payroll/_git/payroll-api/pullrequest/77?_a=files": ("azure_devops", "pull_request", "pull_request:acme!77"),
    "https://app.clickup.com/t/86b2xyz9q": ("clickup", "task", "task:86b2xyz9q"),
    "https://acme.monday.com/boards/1234567890/pulses/9876543210": ("monday", "item", "item:9876543210"),
    "https://acme.atlassian.net/wiki/spaces/browse/pages/123456789/X": ("confluence", "page", "page:123456789"),
    "https://acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan": ("confluence", "page", "page:123456789"),
    "https://acme.atlassian.net/wiki/spaces/HR/pages/123456789": ("confluence", "page", "page:123456789"),
    "https://onedrive.live.com/edit.aspx?resid=ABCDEF0123456789!1234&cid=abcdef0123456789&ithint=file%2cdocx": ("onedrive", "document", "document:abcdef0123456789!1234"),
    "https://teams.microsoft.com/l/message/19:abcDEF0123456789@thread.tacv2/1700000000123": ("teams", "message", "message:19:abcDEF0123456789@thread.tacv2:1700000000123"),
    "https://teams.microsoft.com/l/channel/19%3AabcDEF0123456789%40thread.tacv2/Pricing%20Escalations": ("teams", "channel", "channel:19:abcDEF0123456789@thread.tacv2"),
}
REJECTED = [
    "https://teams.microsoft.com/l/message/19%3Ashort%40thread.tacv2/1700000000123",
    "https://acme.sharepoint.com/sites/HR/_layouts/15/Doc.aspx?sourcedoc=notaguid",
    "https://acme.sharepoint.com/sites/HR/_layouts/15/Doc.aspx?sourcedoc=%7B0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9%7D&sourcedoc=%7B0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F0%7D",
    "https://acme.sharepoint.com.evil.io/_layouts/15/Doc.aspx?sourcedoc=%7B0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9%7D",
    "https://acme.sharepoint.com/sites/HR/Shared%20Documents/Plan.docx",
    "https://app.asana.com/0/home/1201234567890",
    "https://app.asana.com/0/inbox/1201234567890/1",
    "https://acme.sharepoint.com/_layouts/15/Doc.aspx?sourcedoc=&sourcedoc=%7B0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9%7D",
    "https://acme.sharepoint.com/_layouts/15/Doc.aspx?sourcedoc=%7B%7B0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9%7D%7D",
    "https://onedrive.live.com/edit.aspx?resid=&resid=ABCDEF0123456789!1",
    "https://www.figma.com/files/recent",
    "https://figma.com.evil.io/file/AbCdEf1234567890",
    "https://trello.com/c/short",
    "https://acme.freshdesk.com/a/tickets/new",
    "https://acme.pipedrive.com/deal/abc",
    "https://gitlab.com/acme/app/-/merge_requests/new",
    "https://gitlab.com/-/merge_requests/4",
    "https://gitlab.example.com/acme/app/-/issues/7",
    "https://dev.azure.com/acme/P/_workitems/edit/abc",
    "https://dev.azure.com/acme/_workitems/edit/4",
    "https://app.clickup.com/t/12345/CU-77",
    "https://www.monday.com/boards/1/pulses/2",
    "https://acme.monday.com/boards/123",
    "https://acme.atlassian.net/wiki/spaces/HR/pages/edit-v2/123",
    "https://acme.atlassian.net.evil.io/wiki/spaces/HR/pages/123456789",
    "https://onedrive.live.com/edit.aspx?resid=notanid",
    "https://onedrive.live.com/edit.aspx?resid=ABCDEF0123456789!1&resid=ABCDEF0123456789!2",
    "https://onedrive.live.com.evil.io/edit.aspx?resid=ABCDEF0123456789!1234",
    "https://teams.microsoft.com/l/meetup-join/19%3AabcDEF0123456789%40thread.tacv2/0",
    "https://teams.microsoft.com/l/message/19%3AabcDEF0123456789%40thread.tacv2/abc",
    "https://teams.microsoft.com.evil.io/l/channel/19%3AabcDEF0123456789%40thread.tacv2/x",
    "https://app.slack.com/client/T0123ABCDE",
    "https://api.slack.com/archives/C0456FGHIJ/p1700000000123456",
    "https://acme.slack.com/archives/C0456FGHIJ",
    "https://acme.slack.com/archives/x0456fghij/p1700000000123456",
    "https://outlook.office.com/mail/inbox",
    "https://outlook.office.com/mail/inbox/id/short",
    "https://outlook.office.com.evil.io/mail/inbox/id/AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ",
    "https://www.notion.so/acme/Q4-Pricing-Plan",
    "https://www.notion.so/acme/team/Page-0123456789abcdef0123456789abcdef",
    "https://acme.notion.site/Page-0123456789abcdef0123456789abcdef",
    "https://app.asana.com/0/1201234567890/list",
    "https://app.asana.com/0/home/0",
    "https://evil.hubspot.com.attacker.io/contacts/1/record/0-1/2",
    "https://hubspot.com/contacts/1234567/record/0-1/2",
    "https://app.hubspot.com/contacts/1234567/constructor/2",
    "https://app.hubspot.com/contacts/1234567/record/0-1/0",
    "https://app.hubspot.com/contacts/1234567/record/0-1/12abc",
    "https://a.b.zendesk.com/agent/tickets/1",
    "https://acme.zendesk.com/agent/tickets/new",
    "https://acme.zendesk.com/hc/en-us/requests/4521",
    f"https://acme.service-now.com/nav_to.do?uri=incident.do?sys_id={SYS_ID}",
    "https://acme.service-now.com/now/sow/record/incident/short",
    f"https://acme.service-now.com.evil.io/now/sow/record/incident/{SYS_ID}",
]


@pytest.mark.parametrize("url,expected", ACCEPTED.items())
def test_accepted_routes_keep_only_the_bounded_locator(url, expected):
    ref = resource_reference_from_url(url, include_locator=True)
    assert (ref["provider"], ref["resource_kind"], ref["resolver_locator"]) == expected
    assert "SECRET" not in json.dumps(ref) and "https://" not in json.dumps(ref)
    assert ref["resource_ref"].startswith("owg:")
    assert "resolver_locator" not in resource_reference_from_url(url)


@pytest.mark.parametrize("url", REJECTED)
def test_lookalike_hosts_and_unbounded_routes_are_rejected(url):
    assert resource_reference_from_url(url) is None


def test_legacy_and_record_routes_share_identity_on_the_same_host():
    new = resource_reference_from_url("https://app.hubspot.com/contacts/7/record/0-2/9")
    legacy = resource_reference_from_url("https://app.hubspot.com/contacts/7/company/9")
    assert new["resource_ref"] == legacy["resource_ref"]


def test_browser_supplied_references_are_validated_server_side():
    good = {"provider": "zendesk", "resource_kind": "ticket", "host": "acme.zendesk.com",
            "resolver_locator": "ticket:12"}
    assert normalize_resource_reference(good, include_locator=True)
    for bad in ({**good, "host": "zendesk.com"}, {**good, "resolver_locator": "ticket:abc"},
                {**good, "resource_kind": "record"}):
        assert not normalize_resource_reference(bad, include_locator=True)


def test_notion_titles_never_survive_in_paths():
    path = minimize_known_resource_path("www.notion.so", "/acme/Q4-Pricing-Plan-0123456789abcdef0123456789abcdef")
    assert path == "/:page/:page" and "Pricing" not in path
    assert minimize_known_resource_path("app.asana.com", "/0/120/1209/f") == "/0/:project/:id/f"
    assert minimize_known_resource_path("app.asana.com", "/1/1/project/2/task/3") == "/1/:workspace/project/:project/task/:id"


def test_privacy_modes_mask_record_identifiers_in_paths():
    assert minimize_known_resource_path("app.hubspot.com", "/contacts/1234567/record/0-1/987") == \
        "/contacts/:portal/record/0-1/:id"
    assert minimize_known_resource_path("app.hubspot.com", "/contacts/1234567/deal/55/") == "/contacts/:portal/deal/:id/"
    assert minimize_known_resource_path("outlook.office.com", "/mail/inbox/id/AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ") == "/mail/inbox/id/:id"
    assert minimize_known_resource_path("acme.slack.com", "/archives/C0456FGHIJ/p1700000000123456") == \
        "/archives/:channel/:id"
    assert minimize_known_resource_path("app.slack.com", "/client/T0123ABCDE/C0456FGHIJ") == "/client/:team/:channel"
    assert minimize_known_resource_path("teams.microsoft.com", "/l/channel/19%3AabcDEF0123456789%40thread.tacv2/Pricing%20Escalations") == \
        "/l/channel/:thread/:id"
    assert minimize_known_resource_path("acme.zendesk.com", "/agent/tickets/4521") == "/agent/tickets/:id"
    assert minimize_known_resource_path("acme.service-now.com", f"/now/sow/record/incident/{SYS_ID}") == \
        "/now/sow/record/incident/:id"


@pytest.mark.skipif(not shutil.which("node"), reason="node is required for the browser parser")
def test_browser_parser_matches_server_parser():
    urls = list(ACCEPTED) + REJECTED
    script = ("const p=require(process.argv[1]);"
              "console.log(JSON.stringify(JSON.parse(process.argv[2]).map(u=>p.parse(u))))")
    out = subprocess.run(["node", "-e", script, str(ROOT / "browser_extension/resource_reference_parser.js"),
                          json.dumps(urls)], capture_output=True, text=True, timeout=30, check=True)
    browser = json.loads(out.stdout)
    for url, seen in zip(urls, browser):
        server = resource_reference_from_url(url, include_locator=True)
        if server is None:
            assert seen is None, url
        else:
            assert seen and (seen["provider"], seen["resource_kind"], seen["resolver_locator"], seen["host"]) == (
                server["provider"], server["resource_kind"], server["resolver_locator"], server["host"]), url


def test_browser_event_hardening_keeps_opaque_reference_and_masks_path():
    from shared.core.browser_privacy import harden_browser_event
    event = {"event_type": "browser_navigation", "app": "Google Chrome", "window_title": "Ticket 4521",
             "metadata": {"page": {"hostname": "acme.zendesk.com", "pathname": "/agent/tickets/4521", "title": "Ticket"},
                          "resource_reference": {"provider": "zendesk", "resource_kind": "ticket",
                                                 "host": "acme.zendesk.com", "resolver_locator": "ticket:4521"}}}
    context = harden_browser_event(event, {"business_object_references": True})
    ref = context["metadata"]["resource_reference"]
    assert ref["provider"] == "zendesk" and ref["resource_ref"].startswith("owg:r:")
    shown = json.dumps(context["metadata"]).replace(ref["resource_ref"], "")  # random hex, which can contain "4521"
    assert "resolver_locator" not in ref and "4521" not in shown
    assert context["metadata"]["page"]["pathname"] == "/agent/tickets/:id"
    rich = harden_browser_event(event, {"business_object_references": True, "resource_reference_locators": True})
    assert rich["metadata"]["resource_reference"]["resolver_locator"] == "ticket:4521"
    off = harden_browser_event(event, {})
    assert "resource_reference" not in off["metadata"]


def test_goal_hints_point_crm_and_ticket_words_at_the_new_systems():
    from gateway.goal_context import _goal_terms
    _terms, hints = _goal_terms("update the CRM deal after the support ticket")
    assert {"salesforce", "hubspot", "zendesk", "servicenow"} <= set(hints)


def test_support_flow_across_new_systems_becomes_continuity_resources():
    """Zendesk ticket -> HubSpot record -> Slack thread, hardened as ingest does, then continuity."""
    from datetime import datetime, timedelta, timezone
    from shared.core.browser_privacy import harden_browser_event
    from mcp_server.continuity import build_continuity_context
    pages = [
        ("https://acme.zendesk.com/agent/tickets/4521", "Refund request"),
        ("https://app.hubspot.com/contacts/1234567/record/0-2/987654321", "Acme Corp"),
        ("https://acme.slack.com/archives/C0456FGHIJ/p1700000000123456", "#support"),
        ("https://acme.zendesk.com/agent/tickets/4521", "Refund request"),
    ]
    now = datetime.now(timezone.utc)
    rows = []
    for i, (url, title) in enumerate(pages):
        ref = resource_reference_from_url(url, include_locator=True)
        host = ref["host"]
        event = {"event_id": f"e{i}", "observed_at": (now - timedelta(minutes=10 - i)).isoformat(),
                 "event_type": "browser_navigation", "app": "Google Chrome", "window_title": title,
                 "metadata": {"page": {"hostname": host, "pathname": "/", "title": title},
                              "resource_reference": {k: ref[k] for k in
                                                     ("provider", "resource_kind", "host", "resolver_locator")}}}
        rows.append(harden_browser_event(event, {"business_object_references": True}))
    context = build_continuity_context(rows)
    providers = {r["provider"]: r for r in context["resources"]}
    assert set(providers) == {"zendesk", "hubspot", "slack"}
    assert all(r["resource_ref"].startswith("owg:r:") and "resolver_locator" not in r for r in providers.values())
    assert context["coverage"]["distinct_stable_resources"] == 3
    assert context["association_contract"]["temporal_proximity_proves_same_work"] is False
    blob = json.dumps(context)
    # Whole-token match: microsecond timestamps and hex tokens can contain the
    # same digits by chance, which made a plain substring check flaky.
    assert not _contains_identifier("4521", blob) and not _contains_identifier("987654321", blob)


@pytest.mark.parametrize("urls", [
    ("https://outlook.office.com/mail/inbox/id/AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ",
     "https://outlook.office365.com/mail/inbox/id/AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ",
     "https://outlook.live.com/mail/0/inbox/id/AAQkADAwATM0MDAAMS1iNTcwLWI2NTctMDACLTAwCgAQAJ%2BxyZ"),
    ("https://www.notion.so/acme/Plan-0123456789abcdef0123456789abcdef",
     "https://notion.so/acme/Plan-0123456789abcdef0123456789abcdef"),
    ("https://teams.microsoft.com/l/message/19%3AabcDEF0123456789%40thread.tacv2/1700000000123",
     "https://teams.cloud.microsoft/l/message/19%3AabcDEF0123456789%40thread.tacv2/1700000000123"),
])
def test_equivalent_hosts_share_one_fingerprint(urls):
    refs = [resource_reference_from_url(u) for u in urls]
    assert all(refs), urls
    assert len({r["resource_ref"] for r in refs}) == 1


@pytest.mark.parametrize("host,path,leak", [
    ("app.slack.com", "/client/T0123ABCD/C0456FGHIJ/thread/C0456FGHIJ-1700000000.123456", "1700000000"),
    ("app.slack.com", "/client/T0123ABCD/C0456FGHIJ/user_profile/U0999ZZZZ", "U0999ZZZZ"),
    ("acme.service-now.com",
     "/now/nav/ui/classic/params/target/incident.do%3Fsys_id%3D0123456789abcdef0123456789abcdef",
     "0123456789abcdef"),
    ("teams.microsoft.com", "/l/chat/19:abc_def@unq.gbl.spaces/0", "abc_def"),
    ("teams.microsoft.com", "/l/meetup-join/19%3ameeting_XYZ%40thread.v2/0", "meeting_XYZ"),
    ("teams.microsoft.com", "/l/team/19%3aTeamThread%40thread.tacv2/conversations", "TeamThread"),
    ("app.hubspot.com", "/contacts/48151623/objects/0-1/views/all/list", "48151623"),
    ("app.hubspot.com", "/sales/48151623/deals/board", "48151623"),
])
def test_review_followup_routes_mask_identifiers(host, path, leak):
    assert leak not in minimize_known_resource_path(host, path)


@pytest.mark.parametrize("host,path,expected,leaks", [
    ("acme.sharepoint.com", "/:w:/g/personal/jane_doe_acme_com/EaBcD1234efGHijkLMNOpqR", "/:w:/g/:link",
     ("jane_doe", "EaBcD")),
    ("acme.sharepoint.com", "/sites/Finance/Shared Documents/Q3 Layoff Plan.xlsx", "/sites/:site/:path.xlsx",
     ("Finance", "Layoff")),
    ("acme-my.sharepoint.com", "/personal/jane_doe_acme_com/Documents/Salary%20review.docx",
     "/personal/:site/:path.docx", ("jane_doe", "Salary")),
    ("acme.sharepoint.com", "/sites/HR/_layouts/15/Doc.aspx", "/sites/:site/_layouts/15/Doc.aspx", ("HR",)),
    ("1drv.ms", "/w/s!AbCdEf123", "/w/:link", ("AbCdEf",)),
])
def test_sharepoint_and_onedrive_paths_keep_route_shape_only(host, path, expected, leaks):
    masked = minimize_known_resource_path(host, path)
    assert masked == expected
    assert not any(leak in masked for leak in leaks)


@pytest.mark.parametrize("host,path,expected", [
    ("www.dropbox.com", "/s/a1b2c3d4e5f6g7h/Board%20minutes.pdf", "/s/:link"),
    ("www.dropbox.com", "/scl/fi/abc123xyz9/Offer%20letter.pdf", "/scl/fi/:link"),
    ("www.dropbox.com", "/home/Legal/Contracts", "/home/:path"),
    ("app.box.com", "/s/k3j4h5g6f7d8s9a0", "/s/:link"),
    ("app.box.com", "/folder/123456", "/folder/:id"),
    ("drive.google.com", "/drive/folders/1AbCdEfGhIjKlMnOpQrStUv", "/drive/folders/:id"),
    ("drive.google.com", "/drive/u/1/folders/1AbCdEfGhIjKlMnOpQrStUv", "/drive/u/1/folders/:id"),
])
def test_file_sharing_links_and_folders_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize("host,path,expected", [
    ("www.figma.com", "/design/AbCdEf123/Acme-Merger-Deck", "/design/:id/:title"),
    ("acme.atlassian.net", "/wiki/spaces/HR/pages/123456789/Layoff+Plan+2027", "/wiki/spaces/:space/pages/:id/:title"),
    ("acme.atlassian.net", "/browse/HR-1", "/browse/:id"),
    ("trello.com", "/c/AbCd1234/57-fire-jane-doe", "/c/:id/:title"),
    ("miro.com", "/app/board/uXjVN1a2b3c=/", "/app/board/:id/"),
    ("airtable.com", "/appAbCdEf123/tblXyZ123/viwQq", "/:base/:path"),
    ("acme.freshdesk.com", "/a/tickets/4521", "/a/tickets/:id"),
    ("acme.pipedrive.com", "/deal/4521", "/deal/:id"),
    ("www.canva.com", "/design/DAFxyz123/edit", "/design/:id/edit"),
])
def test_title_slug_routes_mask_id_and_title(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize("host,path,label", [
    ("acme.atlassian.net", "/browse/HR-1", "Jira"),
    ("acme.service-now.com", "/now/sow/record/incident/x", "ServiceNow"),
    ("app.asana.com", "/0/1/2", "Asana"),
    ("www.dropbox.com", "/home/:path", "Dropbox"),
    ("app.box.com", "/file/:id", "Box"),
    ("trello.com", "/c/:id/:title", "Trello"),
    ("acme.zoom.us", "/j/:id", "Zoom"),
    ("1drv.ms", "/w/:link", "OneDrive"),
])
def test_masked_routes_still_name_their_work_surface(host, path, label):
    from shared.core.normalizer import safe_surface
    assert safe_surface(hostname=host, pathname=path) == label


def test_title_placeholder_only_when_a_slug_was_present():
    assert minimize_known_resource_path("www.figma.com", "/file/AbCdEf123") == "/file/:id"
    assert minimize_known_resource_path("trello.com", "/b/AbCd1234") == "/b/:id"


@pytest.mark.parametrize("provider,kind,label", [("sharepoint", "document", "SharePoint"),
                                                 ("onedrive", "document", "OneDrive"),
                                                 ("confluence", "page", "Confluence"),
                                                 ("figma", "file", "Figma"), ("trello", "card", "Trello"),
                                                 ("freshdesk", "ticket", "Freshdesk"),
                                                 ("pipedrive", "deal", "Pipedrive")])
def test_document_providers_have_surface_labels(provider, kind, label):
    from server.workflow_evidence import _resource_surface
    assert _resource_surface({"provider": provider, "resource_kind": kind}) == label


@pytest.mark.parametrize("host,path,expected", [
    ("acme.sharepoint.com", "/Shared Documents/Q3 Layoff Plan.xlsx", "/:path.xlsx"),
    ("acme.sharepoint.com", "/Sites/Finance/Shared Documents/Salary review.docx", "/sites/:site/:path.docx"),
    ("acme.atlassian.net", "/wiki/spaces/HR/blog/2026/05/01/123456/Layoff+Announcement",
     "/wiki/spaces/:space/blog/:id/:title"),
    ("acme.atlassian.net", "/wiki/spaces/HR/pages/123456789", "/wiki/spaces/:space/pages/:id"),
    ("acme.atlassian.net", "/wiki/spaces/HR", "/wiki/spaces/:space"),
    ("acme.slack.com", "/archives/C0456FGHIJ", "/archives/:channel"),
    ("acme.slack.com", "/team/U0123ABCD", "/team/:user"),
    ("outlook.office.com", "/calendar/item/AAMkADAwATM0MDAA", "/calendar/item/:id"),
    ("outlook.office.com", "/calendar/deeplink/read/AAMkADAwATM0MDAA", "/calendar/deeplink/read/:id"),
])
def test_second_review_routes_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


def test_goal_hints_cover_new_providers():
    from gateway.goal_context import _APP_HINTS
    assert "confluence" in _APP_HINTS["wiki"]
    assert "freshdesk" in _APP_HINTS["ticket"]
    assert "pipedrive" in _APP_HINTS["deal"]


@pytest.mark.parametrize("title", [
    "acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan",
    "https://acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan?focusedCommentId=1",
])
def test_url_shaped_titles_are_replaced_by_the_hardened_path(title):
    # Found with the extension in real Chromium: on navigation_started the tab
    # title is the raw URL, which bypassed path masking.
    from shared.core.browser_privacy import harden_browser_event
    event = {"app": "Google Chrome", "window_title": title, "event_type": "browser_navigation",
             "metadata": {"source": "browser_extension", "page": {
                 "origin": "https://acme.atlassian.net/", "hostname": "acme.atlassian.net",
                 "pathname": "/wiki/spaces/HR/pages/123456789/Layoff+Plan", "title": title}}}
    out = harden_browser_event(event, {})
    stored = json.dumps(out)
    for leak in ("Layoff", "123456789", "/HR/", "focusedCommentId"):
        assert leak not in stored
    assert out["window_title"] == "acme.atlassian.net/wiki/spaces/:space/pages/:id/:title"


def test_real_titles_are_not_rewritten():
    from shared.core.browser_privacy import harden_browser_event
    event = {"app": "Google Chrome", "window_title": "Q3 plan - Confluence",
             "metadata": {"page": {"hostname": "acme.atlassian.net", "pathname": "/wiki/spaces/HR",
                                   "title": "Q3 plan - Confluence"}}}
    assert harden_browser_event(event, {})["window_title"] == "Q3 plan - Confluence"


def test_url_title_without_www_prefix_is_replaced():
    from shared.core.browser_privacy import harden_browser_event
    title = "figma.com/design/AbCdEf1234567890/Merger-Deck?node-id=1-2"
    event = {"app": "Google Chrome", "window_title": title, "metadata": {"page": {
        "hostname": "www.figma.com", "pathname": "/design/AbCdEf1234567890/Merger-Deck", "title": title}}}
    out = harden_browser_event(event, {})
    assert "Merger" not in json.dumps(out) and out["window_title"] == "www.figma.com/design/:id/:title"


@pytest.mark.parametrize("host,path,expected", [
    ("www.linkedin.com", "/in/anna-svensson-123abc/", "/in/:id/"),
    ("www.linkedin.com", "/messaging/thread/2-YWJjZGVmZ2hpams=/", "/messaging/thread/:id/"),
    ("acme.zoom.us", "/rec/share/AbCdEfGhIjKlMnOp", "/rec/share/:link"),
    ("acme.my.salesforce.com", "/0015g00000AbCdE", "/:id"),
    ("app.clickup.com", "/t/86abc123", "/t/:id"),
    ("gitlab.com", "/acme/secret-project/-/issues/42", "/acme/secret-project/-/issues/:id"),
    ("bitbucket.org", "/acme/secret-repo/pull-requests/42", "/acme/secret-repo/pull-requests/:id"),
])
def test_people_capability_and_record_routes_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize("host,path,expected", [
    ("meet.google.com", "/abc-defg-hij", "/:meeting"),
    ("docs.google.com", "/forms/d/e/1FAIpQLSdAbCdEf/viewform", "/forms/d/e/:id/viewform"),
    ("dashboard.stripe.com", "/customers/cus_AbCdEfGhIjKlMn", "/customers/:id"),
    ("dashboard.stripe.com", "/test/payments/pi_3AbCdEfGhIjKlMnOp", "/test/payments/:id"),
    ("calendly.com", "/anna-svensson/30min", "/:person/30min"),
    ("acme.atlassian.net", "/jira/servicedesk/projects/HR/queues/custom/1/HR-77",
     "/jira/servicedesk/projects/:project/queues/custom/1/:id"),
    ("acme.atlassian.net", "/jira/software/projects/HRX/boards/12", "/jira/software/projects/:project/boards/12"),
    ("acme.workday.com", "/acme/d/inst/247$12345/rel-task/2997$1234.htmld",
     "/acme/d/inst/247$:id/rel-task/2997$:id.htmld"),
])
def test_meeting_payment_scheduling_and_service_desk_routes_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize("host,path,masked", [
    ("dev.azure.com", "/acme/Payroll%20Core/_workitems/edit/4521", "/:org/:project/_workitems/edit/:id"),
    ("dev.azure.com", "/acme/Payroll/_git/payroll-api/pullrequest/77", "/:org/:project/_git/:name/pullrequest/:id"),
    ("dev.azure.com", "/acme/Payroll/_boards/board/t/HR%20Team/Stories", "/:org/:project/_boards/board/t/:name/:name"),
    ("dev.azure.com", "/acme", "/:org"),
    ("gitlab.com", "/acme/sub/app/-/merge_requests/42", "/acme/sub/app/-/merge_requests/:id"),
    ("acme.monday.com", "/boards/1234567890/pulses/9876543210", "/boards/:id/pulses/:id"),
])
def test_dev_and_pm_paths_are_masked(host, path, masked):
    assert minimize_known_resource_path(host, path) == masked


@pytest.mark.parametrize("provider,kind,label", [
    ("gitlab", "merge_request", "GitLab"), ("azure_devops", "work_item", "Azure DevOps"),
    ("clickup", "task", "ClickUp"), ("monday", "item", "monday.com"),
])
def test_dev_and_pm_surfaces_are_labelled(provider, kind, label):
    from server.workflow_evidence import _resource_surface
    assert _resource_surface({"provider": provider, "resource_kind": kind}) == label


def test_dev_and_pm_goal_hints_and_trusted_sites():
    from gateway.goal_context import _APP_HINTS
    from gateway.manager_insights import _TRUSTED_SITES
    assert {"gitlab", "azure_devops"} <= set(_APP_HINTS["pr"])
    assert {"azure_devops", "clickup"} <= set(_APP_HINTS["ticket"])
    sites = dict(_TRUSTED_SITES)
    assert sites["gitlab.com"] == "GitLab" and sites["dev.azure.com"] == "Azure DevOps"


def test_dev_flow_becomes_opaque_continuity_resources():
    from datetime import datetime, timezone
    from shared.core.browser_privacy import harden_browser_event
    from mcp_server.continuity import build_continuity_context
    now = datetime.now(timezone.utc).replace(microsecond=0)
    urls = ["https://dev.azure.com/acme/Payroll/_workitems/edit/4521",
            "https://gitlab.com/acme/payroll/-/merge_requests/42",
            "https://app.clickup.com/t/86b2xyz9q"]
    rows = []
    for i, url in enumerate(urls):
        ref = resource_reference_from_url(url, include_locator=True)
        rows.append(harden_browser_event({
            "event_id": f"d{i}", "observed_at": now.isoformat(), "event_type": "browser_navigation",
            "app": "Google Chrome", "window_title": "work",
            "metadata": {"page": {"hostname": ref["host"], "pathname": "/", "title": "work"},
                         "resource_reference": {k: ref[k] for k in ("provider", "resource_kind", "host", "resolver_locator")}}},
            {"business_object_references": True}))
    context = build_continuity_context(rows)
    assert {r["provider"] for r in context["resources"]} == {"azure_devops", "gitlab", "clickup"}
    blob = json.dumps(context)
    for leak in ("4521", "payroll", "86b2xyz9q", "Payroll"):
        assert not _contains_identifier(leak, blob), leak


@pytest.mark.parametrize("host,path,masked", [
    ("acme.visualstudio.com", "/Payroll/_workitems/edit/4521", "/:project/_workitems/edit/:id"),
    ("app.intercom.com", "/a/inbox/abcd1234/inbox/conversation/123456789012", "/a/inbox/:id/inbox/conversation/:id"),
    ("calendar.google.com", "/calendar/u/0/r/eventedit/abc123xyz", "/calendar/u/0/r/eventedit/:id"),
    ("app.gusto.com", "/employees/12345/compensation", "/employees/:id/compensation"),
    ("app.rippling.com", "/employee/abcdef1234/profile", "/employee/:id/profile"),
    ("app.datadoghq.com", "/dashboard/abc-def-ghi/payroll-latency", "/dashboard/:id/:title"),
    ("us5.datadoghq.com", "/monitors/123456", "/monitors/:id"),
    ("acme.datadoghq.com", "/dashboard/abc-def-ghi/payroll-layoffs", "/dashboard/:id/:title"),
    ("app.clickup.com", "/9011234567/v/b/6-901201234567-2", "/:team/v/b/:id"),
    ("app.clickup.com", "/t/9012345/HR-123", "/t/:id"),
    ("dev.azure.com", "/acme/P/_workitems/edit/1234567", "/:org/:project/_workitems/edit/:id"),
    ("app.smartsheet.com", "/sheets/AbCdEf1234567890", "/sheets/:id"),
    ("coda.io", "/d/Payroll-Plan_dAbCdEf123/Layoffs_su1", "/d/:id/:title"),
    ("app.clickup.com", "/12345/v/li/901234", "/:team/v/li/:id"),
    ("acme.zendesk.com", "/agent/users/123456/requested_tickets", "/agent/users/:id/requested_tickets"),
    ("acme.freshservice.com", "/a/tickets/4521", "/a/tickets/:id"),
    ("app.outreach.io", "/prospects/123456/overview", "/prospects/:id/overview"),
    ("acme.pagerduty.com", "/incidents/Q1ABCDEF2GHIJ", "/incidents/:id"),
])
def test_work_tool_identifiers_are_masked(host, path, masked):
    from shared.core.browser_privacy import sanitize_pathname
    assert minimize_known_resource_path(host, sanitize_pathname(path)) == masked


@pytest.mark.parametrize("path,masked", [
    ("/employees/12345/payroll", "/employees/:id/payroll"),
    ("/patients/4521/chart", "/patients/:id/chart"),
    ("/users/anna.svensson", "/users/:id"),
    ("/customers/acme-corp/invoices", "/customers/:id/invoices"),
    ("/api/v1/users/42/roles", "/api/v1/users/:id/roles"),
    ("/users/new", "/users/new"),
    ("/people/search", "/people/search"),
    ("/users/me/settings", "/users/me/settings"),
    ("/tickets/4521", "/tickets/4521"),
    ("/projects/payroll-migration", "/projects/payroll-migration"),
])
def test_person_segments_are_masked_on_any_site(path, masked):
    assert minimize_known_resource_path("intranet.example.org", path) == masked



@pytest.mark.parametrize("host,path", [
    ("dev.azure.com", "/acme/P/_workitems/edit/123"),
    ("acme.visualstudio.com", "/Payroll/_git/api/pullrequest/77"),
    ("app.clickup.com", "/9011234567/v/b/6-901201234567-2"),
])
def test_route_masking_is_idempotent(host, path):
    from shared.core.browser_privacy import sanitize_pathname
    once = minimize_known_resource_path(host, sanitize_pathname(path))
    assert minimize_known_resource_path(host, once) == once


@pytest.mark.parametrize("host,path,expected", [
    ("github.com", "/acme/client/pull/12", "/acme/client/pull/:id"),
    ("github.com", "/acme/client/issues", "/acme/client/issues"),
    ("gitlab.com", "/acme/client/-/merge_requests/5", "/acme/client/-/merge_requests/:id"),
    ("intranet.example.org", "/users/sign_in", "/users/sign_in"),
])
def test_person_rule_keeps_code_host_and_auth_routes(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


def test_person_segments_are_masked_in_rich_locator_mode_too():
    from shared.core.browser_privacy import harden_browser_event, reharden_synced_browser_event
    url = "https://ehr.example.org/patients/12345/chart"
    event = {"event_type": "browser_navigation", "app": "Chrome", "window_title": "Chart",
             "metadata": {"page": {"hostname": "ehr.example.org", "pathname": "/patients/12345/chart", "title": "Chart"},
                          "target": {"href": url}}}
    meta = harden_browser_event(event, {"business_object_references": True, "resource_reference_locators": True})["metadata"]
    assert meta["page"]["pathname"] == "/patients/:id/chart"
    assert meta["target"]["href"] == "https://ehr.example.org/patients/:id/chart"
    legacy = dict(event, metadata=dict(event["metadata"], privacy={"resource_reference_locators": True}))
    assert reharden_synced_browser_event(legacy)["metadata"]["page"]["pathname"] == "/patients/:id/chart"


def test_gitlab_locator_rejects_dot_segments():
    for locator in ("issue:../..!1", "issue:acme/..!1", "merge_request:./app!2"):
        assert normalize_resource_reference({"provider": "gitlab", "resource_kind": locator.split(":")[0],
                                             "host": "gitlab.com", "resolver_locator": locator}, include_locator=True) is None
def test_manager_insights_label_confluence_routes_as_confluence():
    from gateway.manager_insights import _surface
    def row(path):
        return {"app": "Google Chrome", "metadata": {"page": {"hostname": "acme.atlassian.net", "pathname": path}}}
    assert _surface(row("/wiki/spaces/:space/pages/:id/:title")) == "Confluence"
    assert _surface(row("/browse/:id")) == "Jira"


@pytest.mark.parametrize("path,masked", [
    ("/wiki/display/HR/Layoff+Plan", "/wiki/display/:space/:title"),
    ("/wiki/display/HR", "/wiki/display/:space"),
    ("/wiki/spaces/HR/Pages/123/Layoff", "/wiki/spaces/:space/Pages/:id/:title"),
])
def test_legacy_and_mixed_case_confluence_routes_are_masked(path, masked):
    assert minimize_known_resource_path("acme.atlassian.net", path) == masked


@pytest.mark.parametrize("title,host,expected", [
    ("Amazon.com: Sony WH-1000XM4 Headphones", "www.amazon.com", "Amazon.com: Sony WH-1000XM4 Headphones"),
    ("Amazon.com", "www.amazon.com", "Amazon.com"),
    ("amazon.com/dp/B0863TXGM3", "www.amazon.com", "www.amazon.com/dp/:id"),
    ("localhost.test:8080/admin", "localhost.test", "localhost.test/dp/:id"),
])
def test_url_titles_need_a_path_port_or_browser_form(title, host, expected):
    from shared.core.browser_privacy import _url_as_title
    assert _url_as_title(title, host, "/dp/:id") == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.facebook.com", "/john.smith", "/:person"),
        ("www.facebook.com", "/groups/123", "/groups/123"),
        ("twitter.com", "/janedoe/status/123", "/:person/status/123"),
        ("x.com", "/home", "/home"),
        ("x.com", "/i/flow/login", "/i/flow/login"),
        ("www.instagram.com", "/jane.doe/", "/:person/"),
        ("www.youtube.com", "/@janedoe/videos", "/@:person/videos"),
        ("www.youtube.com", "/watch", "/watch"),
        ("medium.com", "/@janedoe/my-secret-post-abc123", "/@:person/:title"),
    ],
)
def test_social_profile_handles_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("stackoverflow.com", "/users/12345/jane-doe", "/users/:id/:name"),
        ("stackoverflow.com", "/users/12345/jane-doe/activity", "/users/:id/:name/activity"),
        ("example.com", "/users/42/edit-profile", "/users/:id/edit-profile"),
        ("example.com", "/users/42/change_password", "/users/:id/change_password"),
        ("example.com", "/users/new", "/users/new"),
        ("mastodon.social", "/@jane", "/@:person"),
        ("substack.com", "/@jane/posts", "/@:person/posts"),
        ("example.com", "/@", "/@"),
    ],
)
def test_generic_handles_and_profile_name_slugs_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.reddit.com", "/r/python/comments/abc123/my_private_question/", "/r/python/comments/:id/:title/"),
        ("www.reddit.com", "/r/python/comments/abc123/", "/r/python/comments/:id/"),
        ("www.reddit.com", "/r/python/", "/r/python/"),
        ("app.intercom.com", "/a/inbox/abc/inbox/conversation/123", "/a/inbox/:id/inbox/conversation/:id"),
        ("www.pinterest.com", "/janedoe/boards/", "/:person/boards/"),
        ("www.pinterest.com", "/search/pins/", "/search/pins/"),
    ],
)
def test_reddit_intercom_and_pinterest_routes_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.google.com", "/maps/place/123+Main+St,+Springfield/", "/maps/place/:location"),
        ("www.google.com", "/maps/dir/Home/Work+Address/", "/maps/dir/:location"),
        ("www.google.co.uk", "/maps/search/clinic+near+me", "/maps/search/:location"),
        ("www.google.com", "/maps", "/maps"),
        ("www.zillow.com", "/homedetails/123-Main-St-Springfield-IL-62701/12345_zpid/", "/homedetails/:address/:id/"),
        ("venmo.com", "/u/Jane-Doe", "/:person"),
        ("venmo.com", "/account/settings", "/account/settings"),
        ("paypal.me", "/janedoe", "/:person"),
        ("cash.app", "/$janedoe", "/$:person"),
        ("t.me", "/janedoe", "/:person"),
        ("www.indeed.com", "/r/Jane-Doe/abc123", "/r/:person/:id"),
        ("app.docusign.com", "/documents/details/abc-123", "/documents/details/:id"),
    ],
)
def test_map_locations_payment_handles_and_documents_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("acme.instructure.com", "/courses/123/grades/456", "/courses/123/grades/:id"),
        ("classroom.google.com", "/c/NjU0MzIx/a/MTIz/details", "/c/:course/a/:id/details"),
        ("classroom.google.com", "/u/0/c/NjU0MzIx", "/u/0/c/:course"),
        ("portal.kp.org", "/patient/visits/123", "/patient/visits/123"),
        ("app.slack.com", "/team/U12345", "/team/:user"),
        ("www.youtube.com", "/channel/UC123abc", "/channel/:person"),
        ("www.youtube.com", "/c/JaneDoe", "/c/:person"),
        ("www.twitch.tv", "/janedoe", "/:person"),
        ("www.twitch.tv", "/directory/gaming", "/directory/gaming"),
        ("soundcloud.com", "/janedoe/my-song", "/:person/:title"),
        ("vimeo.com", "/user12345", "/:person"),
        ("vimeo.com", "/123456", "/123456"),
        ("www.goodreads.com", "/user/show/123-jane-doe", "/user/show/:id"),
        ("www.strava.com", "/athletes/12345", "/athletes/:id"),
    ],
)
def test_learning_and_media_profile_routes_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("example.com", "/customers/123/order-history", "/customers/:id/order-history"),
        ("example.com", "/users/42/account-settings", "/users/:id/account-settings"),
        ("example.com", "/patients/9/lab-results", "/patients/:id/lab-results"),
        ("stackoverflow.com", "/users/12345/jane-doe", "/users/:id/:name"),
        ("www.goodreads.com", "/author/show/123-jane-doe", "/author/show/:id"),
        ("medium.com", "/towards-data-science/my-secret-post-abc123", "/:publication/:title"),
        ("medium.com", "/tag/python", "/tag/python"),
        ("medium.com", "/me/stories", "/me/stories"),
    ],
)
def test_record_subpages_stay_readable_and_publication_titles_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.instagram.com", "/direct/t/12345", "/direct/t/:id"),
        ("x.com", "/messages/123-456", "/messages/:id"),
        ("www.upwork.com", "/freelancers/~01abc", "/freelancers/:person"),
        ("www.fiverr.com", "/janedoe", "/:person"),
        ("www.fiverr.com", "/categories/graphics", "/categories/graphics"),
        ("angel.co", "/u/jane-doe", "/u/:person"),
        ("wellfound.com", "/u/jane-doe", "/u/:person"),
        ("linktr.ee", "/janedoe", "/:person"),
        ("dribbble.com", "/janedoe", "/:person"),
        ("dribbble.com", "/shots/popular", "/shots/popular"),
        ("crm.zoho.com", "/crm/org123/tab/Contacts/456", "/crm/:org/tab/Contacts/:id"),
    ],
)
def test_portfolio_handles_and_direct_message_threads_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("app.personio.de", "/staff/details/123", "/staff/details/:id"),
        ("acme.hibob.com", "/employee-profile/123", "/employee-profile/:id"),
        ("app.frontapp.com", "/inboxes/teammates/123/open/0/conversation/456",
         "/inboxes/teammates/:id/open/0/conversation/:id"),
    ],
)
def test_hr_and_shared_inbox_records_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.loom.com", "/share/abc123", "/share/:token"),
        ("vimeo.com", "/123456/abcdef12", "/123456/:token"),
        ("vimeo.com", "/123456", "/123456"),
        ("app.grain.com", "/share/recording/abc/def", "/share/recording/:token"),
        ("otter.ai", "/u/abc123", "/u/:token"),
        ("fireflies.ai", "/view/Jane-Doe-1-1::abc123", "/view/:title"),
        ("app.fathom.video", "/calls/123", "/calls/:id"),
        ("app.todoist.com", "/app/project/my-secret-project-2203", "/app/project/:title"),
        ("app.todoist.com", "/app/today", "/app/today"),
        ("app.clickup.com", "/9/docs/abc-123/my-doc", "/9/docs/:id/:title"),
        ("www.figma.com", "/community/file/123/My-design", "/community/file/:id/:title"),
        ("app.mural.co", "/t/acme/m/acme/123/abc", "/t/:workspace/m/:room/:id"),
        ("whimsical.com", "/my-board-ABC123", "/:board"),
        ("lucid.app", "/lucidchart/abc-123/edit", "/lucidchart/:id/edit"),
    ],
)
def test_share_links_recordings_and_board_titles_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.npmjs.com", "/~janedoe", "/~:person"),
        ("www.npmjs.com", "/package/express", "/package/express"),
        ("hub.docker.com", "/r/janedoe/private-img", "/r/:person/private-img"),
        ("hub.docker.com", "/_/postgres", "/_/postgres"),
        # Infrastructure resource names are business objects and stay readable.
        ("console.cloud.google.com", "/storage/browser/acme-data", "/storage/browser/acme-data"),
    ],
)
def test_package_registry_user_pages_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("janedoe.substack.com", "_person.substack.com"),
        ("janedoe.github.io", "_person.github.io"),
        ("jane-doe.tumblr.com", "_person.tumblr.com"),
        ("www.substack.com", "www.substack.com"),
        ("substack.com", "substack.com"),
        ("acme.atlassian.net", "acme.atlassian.net"),
        ("_person.github.io", "_person.github.io"),
    ],
)
def test_personal_site_subdomains_are_masked(host, expected):
    from shared.core.browser_privacy import mask_personal_host
    assert mask_personal_host(host) == expected


def test_personal_hosts_are_masked_in_page_titles_and_links():
    from shared.core.browser_privacy import harden_browser_event, reharden_synced_browser_event
    event = {"app": "Google Chrome", "window_title": "janedoe.substack.com/p/my-post",
             "metadata": {"page": {"hostname": "janedoe.substack.com", "pathname": "/p/my-post"},
                          "target": {"href": "https://janedoe.github.io/cv"}}}
    for out in (harden_browser_event(event, {}), reharden_synced_browser_event(event)):
        blob = repr(out)
        assert "janedoe" not in blob and "my-post" not in blob
        assert out["metadata"]["page"]["hostname"] == "_person.substack.com"
    again = reharden_synced_browser_event(reharden_synced_browser_event(event))
    assert again == reharden_synced_browser_event(again)


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.1177.se", "/mina-sidor/journal/12345", "/mina-sidor/journal/:id"),
        ("www.zocdoc.com", "/doctor/jane-doe-md-123", "/doctor/:id"),
        ("app.carta.com", "/investors/individual/123/portfolio", "/investors/individual/:id/portfolio"),
        ("my.irs.gov", "/account/123", "/account/:id"),
        ("example.com", "/account/settings", "/account/settings"),
        ("example.com", "/account/orders", "/account/orders"),
        ("example.com", "/accounts/billing", "/accounts/billing"),
        ("www.paypal.com", "/activity/payment/ABC123", "/activity/payment/:id"),
        ("wise.com", "/transactions/activities/by-resource/TRANSFER/123",
         "/transactions/activities/by-resource/:type/:id"),
        ("app.revolut.com", "/transactions/abc", "/transactions/:id"),
        ("app.ramp.com", "/cards/abc-123", "/cards/:id"),
    ],
)
def test_health_records_accounts_and_payment_ids_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.airbnb.com", "/users/show/123", "/users/show/:id"),
        ("example.com", "/users/show/42/edit", "/users/show/:id/edit"),
        ("www.airbnb.com", "/trips/v1/abc", "/trips/v1/:id"),
        ("www.uber.com", "/trips/abc", "/trips/:id"),
        ("dev.to", "/janedoe/my-post-1abc", "/:person/:title"),
        ("dev.to", "/t/python", "/t/python"),
        ("codepen.io", "/janedoe/pen/abc", "/:person/pen/abc"),
        ("leetcode.com", "/u/janedoe/", "/u/:person/"),
    ],
)
def test_rails_show_routes_trips_and_dev_profiles_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("mail.proton.me", "/u/0/inbox/abc123", "/u/0/inbox/:id"),
        ("mail.proton.me", "/u/0/inbox", "/u/0/inbox"),
        ("app.fastmail.com", "/mail/Inbox/abc.def", "/mail/Inbox/:id"),
        ("mail.yahoo.com", "/d/folders/1/messages/123", "/d/folders/1/messages/:id"),
        ("app.hey.com", "/topics/123", "/topics/:id"),
        ("app.superhuman.com", "/jane@acme.com/thread/abc", "/:account/thread/:id"),
        ("discord.com", "/channels/123/456", "/channels/:server/:channel"),
        ("discord.com", "/channels/@me/789", "/channels/@me/:channel"),
        ("chat.google.com", "/u/0/dm/abc123", "/u/0/dm/:id"),
        ("cal.com", "/janedoe/30min", "/:person/30min"),
        ("cal.com", "/bookings/upcoming", "/bookings/upcoming"),
        ("meet.jit.si", "/JaneDoeStandup", "/:room"),
        ("whereby.com", "/jane-doe", "/:room"),
        ("app.gather.town", "/app/abc/AcmeOffice", "/app/:space/:name"),
    ],
)
def test_web_mail_chat_and_meeting_room_ids_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


@pytest.mark.parametrize(
    ("host", "path", "expected"),
    [
        ("www.amazon.com", "/hz/wishlist/ls/ABC123", "/hz/wishlist/ls/:id"),
        ("www.amazon.com", "/shop/janedoe", "/shop/:id"),
        ("www.ebay.com", "/usr/janedoe", "/usr/:person"),
        ("www.patreon.com", "/janedoe", "/:person"),
        ("www.patreon.com", "/home", "/home"),
        ("ko-fi.com", "/janedoe", "/:person"),
        ("www.buymeacoffee.com", "/janedoe", "/:person"),
        ("gumroad.com", "/janedoe", "/:person"),
        ("gumroad.com", "/discover", "/discover"),
    ],
)
def test_shopping_and_creator_handles_are_masked(host, path, expected):
    assert minimize_known_resource_path(host, path) == expected


def test_gumroad_creator_subdomain_is_a_personal_host():
    from shared.core.browser_privacy import mask_personal_host
    assert mask_personal_host("janedoe.gumroad.com") == "_person.gumroad.com"
    assert mask_personal_host("app.gumroad.com") == "app.gumroad.com"

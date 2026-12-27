"""Fully local protocol fixtures: no provider OAuth, tokens or sockets."""
from dataclasses import replace
import unittest
from app.knowledge.workspace_mcp_review import (
    CALENDAR_SCOPE, GMAIL_SCOPE, IDENTITY_SCOPES, FixtureIdentity, SyntheticRun,
    Unavailable, private_review_event, self_reminder,
)


def identity(scope=GMAIL_SCOPE):
    return FixtureIdentity("owner", "space", "session", "fixture@example.test",
                           IDENTITY_SCOPES|{scope}, 1000)


def challenge(request_id=1):
    return {"jsonrpc":"2.0","id":request_id,"result":{"resultType":"input_required",
      "requestState":"opaque-fixture-state","inputRequests":{"approval_choice":{
      "method":"elicitation/create","params":{"mode":"form","message":"Review fixture action",
      "requestedSchema":{"type":"object","required":["approval_choice"],"properties":{
      "approval_choice":{"type":"string","title":"Allow action?","enum":["ALLOW_ONCE",
      "ALLOW_AUDIENCE_ALWAYS","DENY_ONCE"],"enumNames":["Once","Always","No"]}}}}}}}}


def run():
    i=identity()
    intent=self_reminder(i,"v1",100)
    return i,SyntheticRun(intent,i,100)


class ReviewTests(unittest.TestCase):
    def test_gmail_exact_payload(self):
        i,r=run()
        endpoint,rpc=r.initial(i,"v1",100,r.intent.digest)
        self.assertEqual(endpoint,"https://gmailmcp.googleapis.com/mcp/v1")
        self.assertEqual(rpc["params"]["name"],"send_message")
        self.assertEqual(rpc["params"]["arguments"]["to"],[i.email])
        self.assertEqual(set(rpc["params"]["arguments"]),{"to","subject","body","includeSignature"})
        self.assertEqual(rpc["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"],"2026-07-28")
        self.assertEqual(r.state,"inflight")
        with self.assertRaises(Unavailable):r.initial(i,"v1",100,r.intent.digest)

    def test_wrong_scope_or_live_fixture(self):
        for i in [identity(CALENDAR_SCOPE),replace(identity(),synthetic=False),
                  replace(identity(),scopes=IDENTITY_SCOPES|{GMAIL_SCOPE,"mail.read"}),
                  replace(identity(),expires_at=100)]:
            with self.assertRaises(Unavailable):self_reminder(i,"v1",100)

    def test_calendar_payload_and_scope(self):
        i=identity(CALENDAR_SCOPE)
        intent=private_review_event(i,"v1","2027-01-01T10:00:00","2027-01-01T10:30:00","Asia/Kolkata",100)
        endpoint,rpc=SyntheticRun(intent,i,100).initial(i,"v1",100,intent.digest)
        self.assertEqual(endpoint,"https://calendarmcp.googleapis.com/mcp/v1")
        a=rpc["params"]["arguments"]
        self.assertEqual((a["calendarId"],a["visibility"],a["notificationLevel"]),("primary","private","NONE"))
        self.assertNotIn("attendees",a)
        with self.assertRaises(Unavailable):private_review_event(identity(),"v1","2027-01-01T10:00:00","2027-01-01T10:30:00","Asia/Kolkata",100)

    def test_calendar_ambiguous_dst(self):
        i=identity(CALENDAR_SCOPE)
        with self.assertRaises(Unavailable):private_review_event(i,"v1","2027-11-07T01:30:00","2027-11-07T02:00:00","America/New_York",100)

    def test_exact_review_guard(self):
        i,r=run()
        for altered,version,now,digest in [(replace(i,owner="other"),"v1",100,r.intent.digest),
           (i,"v2",100,r.intent.digest),(i,"v1",401,r.intent.digest),(i,"v1",100,"wrong")]:
            with self.assertRaises(Unavailable):r.initial(altered,version,now,digest)
        self.assertEqual(r.state,"review")

    def test_unchanged_replay_and_once_only(self):
        i,r=run()
        _,first=r.initial(i,"v1",100,r.intent.digest)
        r.ingest(challenge())
        self.assertEqual(r.state,"awaiting_human")
        self.assertEqual([c["value"] for c in r.prompt["choices"]],["ALLOW_ONCE","DENY_ONCE"])
        for choice in ["ALLOW_AUDIENCE_ALWAYS","ALLOW_TOOL_ALWAYS"]:
            with self.assertRaises(Unavailable):r.continue_review(i,"v1",100,r.prompt_digest(),choice)
        with self.assertRaises(Unavailable):r.continue_review(i,"v1",100,"wrong","ALLOW_ONCE")
        _,second=r.continue_review(i,"v1",100,r.prompt_digest(),"ALLOW_ONCE")
        self.assertEqual(first["params"]["arguments"],second["params"]["arguments"])
        self.assertEqual(second["params"]["requestState"],"opaque-fixture-state")
        self.assertEqual(second["params"]["inputResponses"]["approval_choice"]["content"]["approval_choice"],"ALLOW_ONCE")
        r.ingest({"jsonrpc":"2.0","id":2,"result":{"resultType":"complete","content":[]}})
        self.assertEqual(r.state,"completed_unverified")

    def test_cancel(self):
        i,r=run()
        r.initial(i,"v1",100,r.intent.digest);r.ingest(challenge())
        _,next_call=r.continue_review(i,"v1",100,r.prompt_digest(),"cancel")
        self.assertEqual(next_call["params"]["inputResponses"],{"approval_choice":{"action":"cancel"}})
        r.ingest({"jsonrpc":"2.0","id":2,"result":{"resultType":"complete","isError":True}})
        self.assertEqual(r.state,"provider_error")

    def test_unsupported_schema_stops(self):
        i,r=run()
        r.initial(i,"v1",100,r.intent.digest)
        c=challenge();c["result"]["inputRequests"]["approval_choice"]["params"]["mode"]="url"
        r.ingest(c)
        self.assertEqual(r.state,"uncertain")

    def test_second_challenge_stops(self):
        i,r=run()
        r.initial(i,"v1",100,r.intent.digest);r.ingest(challenge())
        r.continue_review(i,"v1",100,r.prompt_digest(),"ALLOW_ONCE")
        r.ingest(challenge(2));self.assertEqual(r.state,"uncertain")

    def test_unknown_result_no_retry(self):
        i,r=run()
        r.initial(i,"v1",100,r.intent.digest);r.uncertain()
        self.assertEqual(r.state,"uncertain")
        with self.assertRaises(Unavailable):r.initial(i,"v1",100,r.intent.digest)

    def test_unknown_rpc_id_stops(self):
        i,r=run()
        r.initial(i,"v1",100,r.intent.digest)
        r.ingest(challenge(2));self.assertEqual(r.state,"uncertain")

    def test_forged_arguments_rejected(self):
        i,r=run()
        r.intent=replace(r.intent,arguments_json='{"to":["other@example.test"]}')
        with self.assertRaises(Unavailable):r.initial(i,"v1",100,r.intent.digest)

    def test_source_change_while_waiting(self):
        i,r=run()
        r.initial(i,"v1",100,r.intent.digest);r.ingest(challenge())
        for new_identity,new_version,new_now in [(replace(i,session="new"),"v1",100),(i,"v2",100),(i,"v1",401)]:
            with self.assertRaises(Unavailable):r.continue_review(new_identity,new_version,new_now,r.prompt_digest(),"ALLOW_ONCE")
        self.assertEqual(r.state,"awaiting_human")

    def test_provider_denial_not_success(self):
        i,r=run()
        r.initial(i,"v1",100,r.intent.digest);r.ingest(challenge())
        _,rpc=r.continue_review(i,"v1",100,r.prompt_digest(),"DENY_ONCE")
        self.assertEqual(rpc["params"]["inputResponses"]["approval_choice"]["content"]["approval_choice"],"DENY_ONCE")
        r.ingest({"jsonrpc":"2.0","id":2,"result":{"resultType":"complete","isError":True}})
        self.assertEqual(r.state,"provider_error")

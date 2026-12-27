import base64,hashlib,json,sqlite3
from contextlib import contextmanager
import unittest
from urllib.parse import urlparse,parse_qs
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from app.knowledge.workspace_mcp_oauth import SyntheticOAuth,TOKEN_URL,JWKS_URL,REVOKE_URL
from app.knowledge.workspace_mcp_integration import MCPReviewJournal,SyntheticWorkspaceIntegration
from app.knowledge.workspace_mcp_review import Unavailable,GMAIL_SCOPE,IDENTITY_SCOPES
from app.knowledge.evidence_requests import RequestConflict

KEY=("owner","space","session")
TICKET="fixture-ticket"

class SignedFixture:
    def __init__(self):
        self.private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        self.jwk=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.private.public_key()))
        self.jwk.update(kid="fixture",alg="RS256")
        self.expected={}
        self.override={}
        self.calls=[]
    def __call__(self,url,params):
        self.calls.append(url)
        if url==JWKS_URL:return {"keys":[self.jwk]}
        if url==REVOKE_URL:return {}
        if url!=TOKEN_URL:raise AssertionError("Unexpected fixture URL")
        token="synthetic-access-token"
        claims={"iss":"https://accounts.google.com","aud":"fixture-client","sub":"fixture-sub",
            "email":"fixture@example.test","email_verified":True,"iat":100,"exp":700,
            "nonce":self.expected["nonce"][0],"at_hash":base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest()[:16]).decode().rstrip("=")}
        claims.update(self.override)
        return {"access_token":token,"token_type":"Bearer","expires_in":600,
                "scope":self.expected["scope"][0],"id_token":jwt.encode(claims,self.private,algorithm="RS256",headers={"kid":"fixture"})}

class Journal(MCPReviewJournal):
    def __init__(self):
        self.conn=sqlite3.connect(":memory:")
        self.conn.row_factory=sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE workspaces(id TEXT PRIMARY KEY,owner_user_id TEXT);
        INSERT INTO workspaces VALUES('space','owner');
        CREATE TABLE evidence_requests(id TEXT PRIMARY KEY,workspace_id TEXT,source_id TEXT,source_revision TEXT,row_version INTEGER,state TEXT);
        INSERT INTO evidence_requests VALUES('fixture-ticket','space','source','revision',1,'OPEN');
        CREATE TABLE workspace_mcp_reservations(ticket_id TEXT, service TEXT, owner_user_id TEXT,
            request_version INTEGER,intent_digest TEXT,status TEXT,PRIMARY KEY(ticket_id,service));
        """)
    @contextmanager
    def _transaction(self,workspace,owner,write=False):
        if (workspace,owner)!=("space","owner"):raise Unavailable("wrong owner")
        with self.conn:yield self.conn
    def _source(self,conn,workspace,source_id,write=False):
        return {"revision":"revision"}

def challenge():
    return {"jsonrpc":"2.0","id":1,"result":{"resultType":"input_required","requestState":"opaque",
        "inputRequests":{"approval_choice":{"method":"elicitation/create","params":{"mode":"form","message":"Fixture prompt",
         "requestedSchema":{"type":"object","required":["approval_choice"],"properties":{"approval_choice":{
         "type":"string","title":"Allow?","enum":["ALLOW_ONCE","DENY_ONCE"],"enumNames":["Once","No"]}}}}}}}}

class Integration(unittest.TestCase):
    def setUp(self):
        self.f=SignedFixture();self.o=SyntheticOAuth(fixture_transport=self.f,client_id="fixture-client",now=lambda:100)
        self.j=Journal();self.calls=[]
    def link(self,service="gmail"):
        self.f.expected=parse_qs(urlparse(self.o.start(KEY,service)).query)
        result=self.o.complete(KEY,service,self.f.expected["state"][0],"fixture-code")
        self.assertFalse(result["linked"])
        with self.assertRaises(Unavailable):self.o.identity(KEY,service)
        self.o.confirm(KEY,service,result["link_review_id"])
    def transport(self,url,payload):
        self.calls.append((url,payload))
        # Persisted reservation exists *before* any fixture call.
        self.assertIn(self.j.receipt("space","owner",TICKET,"gmail")["status"],{"reserved","awaiting_human"})
        return challenge() if len(self.calls)==1 else {"jsonrpc":"2.0","id":2,"result":{"resultType":"complete","content":[]}}
    def test_full_owner_bound_lifecycle(self):
        self.link()
        r=SyntheticWorkspaceIntegration(self.o,self.transport,now=lambda:100)
        p=r.preview(KEY,"gmail",self.j,TICKET,1)
        state=r.confirm(KEY,"gmail",self.j,TICKET,1,p["review_digest"])
        self.assertEqual(state["state"],"awaiting_human")
        self.assertEqual(self.j.receipt("space","owner",TICKET,"gmail")["status"],"awaiting_human")
        state=r.respond(KEY,"gmail",self.j,TICKET,1,state["form_digest"],"ALLOW_ONCE")
        self.assertEqual(state["state"],"completed_unverified")
        self.assertEqual(self.calls[0][1]["params"]["arguments"],self.calls[1][1]["params"]["arguments"])
        with self.assertRaises(Unavailable):r.preview(KEY,"gmail",self.j,TICKET,1)
        r.disconnect(KEY,"gmail",self.j)
        self.assertIsNone(self.j.conn.execute("SELECT intent_digest FROM workspace_mcp_reservations").fetchone()[0])
        self.assertEqual(len(self.calls),2)
        with self.assertRaises(Unavailable):self.o.identity(KEY,"gmail")
    def test_state_owner_mismatch(self):
        self.f.expected=parse_qs(urlparse(self.o.start(KEY,"gmail")).query)
        with self.assertRaises(Unavailable):self.o.complete(("other","space","session"),"gmail",self.f.expected["state"][0],"fixture-code")
        self.assertEqual(self.f.calls,[])
    def test_invalid_oidc(self):
        for service in ("gmail","calendar"):
            self.f.override={"email_verified":False}
            self.f.expected=parse_qs(urlparse(self.o.start(KEY,service)).query)
            with self.assertRaises(Unavailable):self.o.complete(KEY,service,self.f.expected["state"][0],"fixture-code")
    def test_stale_before_reservation(self):
        self.link();r=SyntheticWorkspaceIntegration(self.o,self.transport,now=lambda:100)
        p=r.preview(KEY,"gmail",self.j,TICKET,1)
        self.j.conn.execute("UPDATE evidence_requests SET row_version=2")
        with self.assertRaises(RequestConflict):r.confirm(KEY,"gmail",self.j,TICKET,1,p["review_digest"])
        self.assertEqual(self.calls,[])
    def test_uncertain_never_replayed(self):
        self.link()
        def dropped(url,payload):raise TimeoutError()
        r=SyntheticWorkspaceIntegration(self.o,dropped,now=lambda:100)
        p=r.preview(KEY,"gmail",self.j,TICKET,1)
        self.assertEqual(r.confirm(KEY,"gmail",self.j,TICKET,1,p["review_digest"])["state"],"uncertain")
        r2=SyntheticWorkspaceIntegration(self.o,dropped,now=lambda:100)
        with self.assertRaises(Unavailable):r2.preview(KEY,"gmail",self.j,TICKET,1)

    def test_reconnect_disconnect_state_lifecycle(self):
        self.assertEqual(self.o.status(KEY,"gmail")["phase"],"disconnected")
        old=parse_qs(urlparse(self.o.start(KEY,"gmail")).query)
        self.assertEqual(self.o.status(KEY,"gmail")["phase"],"pending")
        self.o.disconnect(KEY,"gmail")
        self.assertEqual(self.o.status(KEY,"gmail")["phase"],"disconnected")
        new=parse_qs(urlparse(self.o.start(KEY,"gmail")).query)
        self.assertNotEqual(old["state"],new["state"])
        with self.assertRaises(Unavailable):self.o.complete(KEY,"gmail",old["state"][0],"fixture-code")
        self.f.expected=new
        link=self.o.complete(KEY,"gmail",new["state"][0],"fixture-code")
        self.assertEqual(self.o.status(KEY,"gmail")["phase"],"review")
        self.o.confirm(KEY,"gmail",link["link_review_id"])
        self.assertEqual(self.o.status(KEY,"gmail")["phase"],"linked")
        self.assertFalse(self.o.status(KEY,"gmail")["live_connected"])
        self.o.disconnect(KEY,"gmail")
        self.assertEqual(self.o.status(KEY,"gmail")["phase"],"disconnected")
        with self.assertRaises(Unavailable):self.o.identity(KEY,"gmail")

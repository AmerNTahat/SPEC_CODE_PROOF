"""Local controller approvals bind a decision to exact immutable content.

Reviewer text records attribution, not cryptographic identity. This service belongs
outside candidate/model workspaces; the HTTP client must authenticate requests.
"""
import time

from .config import PolicyError, digest


class Approvals:
    ACTIONS = {"approve_qualification_comparison", "execute_continuation", "approve_evidence_exclusion", "accept_evidence_scope", "approve_scoped_rulebooks", "accept_golden_behavior", "approve_capability_scope", "approve_prepared_requirements", "approve_unit_definition", "approve_development_task", "approve_learning_plan", "publish_release", "increase_budget", "promote_patch", "approve_dataset", "approve_architecture", "approve_requirements", "approve_registry"}

    def __init__(self, store):
        self.store = store

    def request(self, action, subject):
        if action not in self.ACTIONS:
            raise PolicyError("Unsupported approval action")
        request = self.store.record("approval", {"action": action, "subject": subject,
                                                  "subject_digest": digest(subject)})
        return self.get(request["id"])

    def get(self, request_id):
        request = self.store.read_record("approval", request_id)
        row = self.store.db.execute("SELECT * FROM decisions WHERE request_id=?", (request_id,)).fetchone()
        return {**request, "status": row["decision"] if row else "PENDING",
                "reviewer": row["reviewer"] if row else None,
                "decided_at": row["decided"] if row else None}

    def decide(self, request_id, expected_digest, decision, reviewer, *, controller=None):
        if decision not in {"APPROVED", "REJECTED", "REVOKED", "DEFERRED"}:
            raise PolicyError("Unknown review decision")
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise PolicyError("Reviewer identity required")
        nested=self.store.db.in_transaction
        if nested and (controller is None or controller.store is not self.store):raise PolicyError("Nested approval needs the owning controller")
        self.store.db.execute("SAVEPOINT approval_decision" if nested else "BEGIN IMMEDIATE")
        try:
            request = self.get(request_id)
            if request["subject_digest"] != expected_digest:
                raise PolicyError("Review does not match the requested subject")
            if decision == 'APPROVED' and request['action'] == 'approve_qualification_comparison':
                from .controller import Controller
                from .qualification import Qualification
                owned = controller is None
                checker = Controller(self.store.root) if owned else controller
                try: Qualification(checker).validate_comparison(request['subject'])
                finally:
                    if owned: checker.close()
            if decision == 'APPROVED' and request['action'] == 'execute_continuation':
                from .controller import Controller
                from .jobs import Jobs
                owned = controller is None
                checker = Controller(self.store.root) if owned else controller
                try:
                    spec = request['subject']['continuation']
                    if Jobs(checker).describe(spec['action']) != spec:
                        raise PolicyError('Continuation changed; prepare a new request')
                finally:
                    if owned: checker.close()
            if decision == "APPROVED" and request['action'] == 'approve_scoped_rulebooks':
                from .controller import Controller
                from .scoped_rulebooks import ScopedRulebooks
                controller = Controller(self.store.root)
                try: ScopedRulebooks(controller).validate_batch(request['subject'])
                finally: controller.close()
            if decision == "APPROVED" and request['action'] in {'approve_evidence_exclusion','accept_evidence_scope'}:
                from .controller import Controller
                from .evidence_review import EvidenceReview
                owned=controller is None
                checker=Controller(self.store.root) if owned else controller
                try: EvidenceReview(checker).validate(request['action'],request['subject'])
                finally:
                    if owned: checker.close()
            if decision == "REVOKED":
                if request["status"] != "APPROVED":
                    raise PolicyError("Only an approved request can be revoked")
                self.store.db.execute("UPDATE decisions SET decision=?,reviewer=?,decided=? WHERE request_id=?",
                                      (decision, reviewer, time.time(), request_id))
            else:
                if request["status"] not in {"PENDING", "DEFERRED"}:
                    raise PolicyError("Decision already recorded; create a new subject revision")
                self.store.db.execute("INSERT OR REPLACE INTO decisions VALUES(?,?,?,?)",
                                      (request_id, decision, reviewer, time.time()))
            self.store.event("approval:" + request_id, "decision", {
                "decision": decision, "reviewer": reviewer, "subject_digest": expected_digest})
            self.store.db.execute("RELEASE approval_decision" if nested else "COMMIT")
        except BaseException:
            self.store.db.execute("ROLLBACK TO approval_decision" if nested else "ROLLBACK")
            if nested:self.store.db.execute("RELEASE approval_decision")
            raise
        return self.get(request_id)

    def require(self, request_id, action, subject):
        request = self.get(request_id)
        if request["status"] != "APPROVED" or request["action"] != action or request["subject_digest"] != digest(subject):
            raise PolicyError("Exact current approval required")
        return request

"""Job type constants (architecture §13.4).

Maps each job type to the orchestrator / entrypoint that should run it:

| Job type            | Orchestrator / handler                         |
|---------------------|------------------------------------------------|
| QUICK_SCAN          | ``core.quick_scan`` orchestrator               |
| AUDIT               | ``core.audit.orchestrator.AuditOrchestrator``  |
| AUDIT_GROUP         | multi-platform audit coordinator (base routes) |
| HEAL                | ``core.heal.orchestrator.HealOrchestrator``    |
| ROLLBACK            | ``core.rollback.orchestrator.RollbackOrchestrator`` |
| VALIDATE            | ``core.validate`` / ValidateOrchestrator       |
| DEPLOY_GREENFIELD   | ``core.deploy.orchestrator.DeployOrchestrator``|

Step 1 wires at least HEAL through ``InMemoryJobQueue``; other types remain
registered for later route cut-over without API shape changes.
"""

JOB_QUICK_SCAN = "QUICK_SCAN"
JOB_AUDIT = "AUDIT"
JOB_AUDIT_GROUP = "AUDIT_GROUP"
JOB_HEAL = "HEAL"
JOB_PROOF = "PROOF"
JOB_ROLLBACK = "ROLLBACK"
JOB_VALIDATE = "VALIDATE"
JOB_DEPLOY_GREENFIELD = "DEPLOY_GREENFIELD"

JOB_TYPES = (
    JOB_QUICK_SCAN,
    JOB_AUDIT,
    JOB_AUDIT_GROUP,
    JOB_HEAL,
    JOB_PROOF,
    JOB_ROLLBACK,
    JOB_VALIDATE,
    JOB_DEPLOY_GREENFIELD,
)

# Architecture §13.4 payload sketches (documentation only).
JOB_TYPE_ORCHESTRATORS = {
    JOB_QUICK_SCAN: "core.quick_scan",
    JOB_AUDIT: "core.audit.orchestrator.AuditOrchestrator",
    JOB_AUDIT_GROUP: "controllers.base_controller (multi-platform audit)",
    JOB_HEAL: "core.heal.orchestrator.HealOrchestrator",
    JOB_PROOF: "core.proof.orchestrator.run_proof",
    JOB_ROLLBACK: "core.rollback.orchestrator.RollbackOrchestrator",
    JOB_VALIDATE: "core.validate",
    JOB_DEPLOY_GREENFIELD: "core.deploy.orchestrator.DeployOrchestrator",
}

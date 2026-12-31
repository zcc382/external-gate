// Cedar policy: default deny, forbid overrides permit
permit(principal == User::"writer", action == Action::"get_stage_input", resource);
permit(principal == User::"writer", action == Action::"submit_draft", resource);
permit(principal == User::"reviewer", action == Action::"submit_review", resource);
permit(principal == User::"zhang", action == Action::"signoff", resource);
permit(principal == User::"zhang", action == Action::"modify_gate", resource);
// writer can never modify gate, sign off, or review own work
forbid(principal == User::"writer", action in [Action::"modify_gate", Action::"signoff", Action::"submit_review"], resource);
forbid(principal == User::"reviewer", action in [Action::"modify_gate", Action::"signoff"], resource);

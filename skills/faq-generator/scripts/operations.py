"""Bind Agent-authored atomic operations to steps, target boxes and semantic review."""

ACTIONS = ('Click', 'Select', 'Input', 'Navigate', 'Observe')



"""
========================================================================================================================
Check Atomic Operation Inventory
========================================================================================================================
"""
def check_operation_inventory(plan):
    """Validate explicit operations; never infer semantic order from box count."""
    operations = plan.get('operations')
    if not isinstance(operations, list) or not operations:
        raise ValueError('Operation inventory is required; review the solution and declare atomic operations')
    steps = {step['id']: step for step in plan['steps']}
    expected = []
    targets = {}
    for step in plan['steps']:
        children = step.get('substeps', [])
        for action in children or [step]:
            key = (step['id'], action['id'] if children else None)
            expected.append(key)
            targets[key] = action
    ids, actual = set(), []
    for operation in operations:
        if not isinstance(operation, dict):
            raise ValueError('Each operation must be an object')
        identifier = operation.get('id')
        if not isinstance(identifier, str) or not identifier.strip() or identifier in ids:
            raise ValueError('Operation IDs must be unique and nonempty')
        ids.add(identifier)
        for field in ('step_id', 'instruction', 'solution_evidence', 'target_ui_element'):
            if not isinstance(operation.get(field), str) or not operation[field].strip():
                raise ValueError('Operation '+field+' must be a nonempty string')
        if operation.get('action_type') not in ACTIONS:
            raise ValueError('Operation action_type is invalid')
        step_id = operation['step_id']
        child_id = operation.get('substep_id')
        if child_id is not None and (not isinstance(child_id, str) or not child_id.strip()):
            raise ValueError('Operation substep_id must be nonempty when supplied')
        if step_id not in steps:
            raise ValueError('Operation refers to an unknown step')
        siblings = [item for item in operations if isinstance(item, dict) and item.get('step_id') == step_id]
        if len(siblings) > 1 and len(steps[step_id].get('substeps', [])) < 2:
            raise ValueError('Multiple operations in '+step_id+' require ordered substeps')
        key = (step_id, child_id)
        target = targets.get(key)
        if target is None:
            raise ValueError('Operation binding does not identify a declared step/substep')
        if any(operation[field] != target[field] for field in ('instruction', 'solution_evidence')):
            raise ValueError('Operation instruction/evidence differs from its bound action')
        actual.append(key)
    if actual != expected:
        raise ValueError('Operations must cover every step/substep exactly once in solution order')
    return operations



"""
========================================================================================================================
Check Independent Operation Assessment
========================================================================================================================
"""
def check_operation_review(plan, review, errors, pending):
    """Require a separate solution-to-operation decomposition assessment."""
    assessment = review.get('operation_assessment')
    if assessment is None:
        pending.append('Operation decomposition assessment not recorded')
        return
    if not isinstance(assessment, dict):
        errors.append('Operation assessment must be an object')
        return
    if assessment.get('solution_sha256') != plan['solution_sha256']:
        errors.append('Operation assessment is stale for the solution')
    records = assessment.get('steps')
    if not isinstance(records, list) or len(records) != len(plan['steps']):
        errors.append('Operation assessment must cover every main step')
        return
    for step, record in zip(plan['steps'], records):
        operations = [item for item in plan['operations'] if item['step_id'] == step['id']]
        expected = [item['id'] for item in operations]
        if not isinstance(record, dict):
            errors.append('Operation assessment step must be an object')
            continue
        if record.get('step_id') != step['id'] or record.get('operation_ids') != expected:
            errors.append('Operation assessment order/coverage differs from the plan')
        classification = 'ordered' if len(operations) > 1 else 'single'
        if record.get('classification') != classification:
            errors.append('Operation assessment classification differs from the operation count')
        if not isinstance(record.get('rationale'), str) or not record['rationale'].strip():
            pending.append('Operation assessment requires a semantic rationale for '+step['id'])

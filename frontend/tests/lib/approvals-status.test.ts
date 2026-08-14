import type { DeployRequest } from '@/lib/api/approvals-api';
import {
  canReRequest,
  canRequestRollback,
  describeDeployRequest,
  isStrandedApproval,
  isTerminalRunState,
  matchesDeployRequestFilter,
} from '@/lib/approvals-status';

function request(overrides: Partial<DeployRequest> = {}): DeployRequest {
  return {
    id: 1,
    project_id: 10,
    config_id: 20,
    deployment_type: 'aep',
    status: 'pending',
    action: 'heal',
    payload: {},
    payload_summary: null,
    runnable: true,
    run_status: null,
    run_completed_at: null,
    run_error: null,
    requested_by_user_id: 2,
    requested_by_email: 'editor@example.com',
    requested_by_role: 'editor',
    reviewed_by_user_id: null,
    reviewed_by_email: null,
    review_comment: null,
    implementation_id: null,
    available_actions: [],
    created_at: '2026-07-11T10:00:00+00:00',
    updated_at: '2026-07-11T10:05:00+00:00',
    ...overrides,
  };
}

describe('describeDeployRequest', () => {
  it('labels the queue lifecycle states', () => {
    expect(describeDeployRequest(request()).tone).toBe('pending');
    expect(describeDeployRequest(request()).label).toMatch(/^Requested at /);

    const rejected = describeDeployRequest(
      request({ status: 'rejected', review_comment: 'not now' }),
    );
    expect(rejected.tone).toBe('failure');
    expect(rejected.label).toMatch(/^Rejected at /);
    expect(rejected.comment).toBe('not now');

    expect(describeDeployRequest(request({ status: 'cancelled' })).tone).toBe('muted');
  });

  it('reads the PERSISTED run outcome (never a live config join)', () => {
    const healed = describeDeployRequest(
      request({
        status: 'approved',
        implementation_id: 'impl_1',
        run_status: 'completed',
        run_completed_at: '2026-07-11T11:00:00+00:00',
      }),
    );
    expect(healed.tone).toBe('success');
    expect(healed.label).toMatch(/^Healed at /);
  });

  it('shows Failed — re-request needed with the run error (P4)', () => {
    const failed = describeDeployRequest(
      request({
        status: 'approved',
        implementation_id: 'impl_1',
        run_status: 'failed',
        run_error: 'Adobe exploded',
      }),
    );
    expect(failed.label).toBe('Failed — re-request needed');
    expect(failed.tone).toBe('failure');
    expect(failed.comment).toBe('Adobe exploded');
  });

  it('labels rollbacks with the ROLLBACK run own timestamp', () => {
    const rolledBack = describeDeployRequest(
      request({
        action: 'rollback',
        status: 'approved',
        implementation_id: 'rollback_20_123',
        run_status: 'rolled_back',
        run_completed_at: '2026-07-11T12:34:00+00:00',
      }),
    );
    expect(rolledBack.tone).toBe('success');
    expect(rolledBack.label).toMatch(/^Rolled back at /);
  });

  it('distinguishes running from awaiting-run', () => {
    expect(
      describeDeployRequest(
        request({ status: 'approved', implementation_id: 'impl_1', run_status: 'running' }),
      ).label,
    ).toBe('Healing…');
    expect(
      describeDeployRequest(
        request({
          action: 'rollback',
          status: 'approved',
          implementation_id: 'impl_1',
          run_status: 'running',
        }),
      ).label,
    ).toBe('Rolling back…');
    expect(describeDeployRequest(request({ status: 'approved' })).label).toBe(
      'Approved — awaiting run',
    );
  });
});

describe('lifecycle predicates', () => {
  it('terminal states free the audit row (re-request path)', () => {
    expect(isTerminalRunState(request())).toBe(false);
    expect(isTerminalRunState(request({ status: 'approved' }))).toBe(false);
    expect(
      isTerminalRunState(request({ status: 'approved', run_status: 'running' })),
    ).toBe(false);
    for (const run_status of ['completed', 'failed', 'rolled_back'] as const) {
      expect(isTerminalRunState(request({ status: 'approved', run_status }))).toBe(true);
    }
    expect(isTerminalRunState(request({ status: 'rejected' }))).toBe(true);
    expect(isTerminalRunState(request({ status: 'cancelled' }))).toBe(true);
  });

  it('stranded approvals are approved with no run bound', () => {
    expect(isStrandedApproval(request({ status: 'approved' }))).toBe(true);
    expect(
      isStrandedApproval(request({ status: 'approved', implementation_id: 'impl_1' })),
    ).toBe(false);
    expect(isStrandedApproval(request())).toBe(false);
  });

  it('rollback can be requested only for completed heal runs', () => {
    expect(
      canRequestRollback(request({ status: 'approved', run_status: 'completed' })),
    ).toBe(true);
    expect(
      canRequestRollback(
        request({ action: 'rollback', status: 'approved', run_status: 'completed' }),
      ),
    ).toBe(false);
    expect(canRequestRollback(request({ status: 'approved', run_status: 'failed' }))).toBe(false);
    expect(canRequestRollback(request({ status: 'approved' }))).toBe(false);
  });

  it('a completed or in-flight rollback of the same deploy blocks a duplicate request', () => {
    const heal = request({
      id: 3,
      status: 'approved',
      run_status: 'completed',
      implementation_id: 'aep_impl_61_1783809649',
    });
    const rollbackOf = (overrides: Partial<DeployRequest>) =>
      request({
        id: 4,
        action: 'rollback',
        payload: { implementation_id: 'aep_impl_61_1783809649' },
        ...overrides,
      });

    // live 2026-07-12: request #4 rolled #3 back — #3 must stop offering rollback
    expect(
      canRequestRollback(heal, [heal, rollbackOf({ status: 'approved', run_status: 'rolled_back' })]),
    ).toBe(false);
    expect(canRequestRollback(heal, [heal, rollbackOf({ status: 'pending', run_status: null })])).toBe(
      false,
    );
    expect(
      canRequestRollback(heal, [heal, rollbackOf({ status: 'approved', run_status: 'running' })]),
    ).toBe(false);
    // failed / rejected / cancelled rollbacks free the heal again
    expect(
      canRequestRollback(heal, [heal, rollbackOf({ status: 'approved', run_status: 'failed' })]),
    ).toBe(true);
    expect(canRequestRollback(heal, [heal, rollbackOf({ status: 'rejected', run_status: null })])).toBe(
      true,
    );
    // a rollback of a DIFFERENT deploy does not block
    expect(
      canRequestRollback(heal, [
        heal,
        rollbackOf({
          status: 'approved',
          run_status: 'rolled_back',
          payload: { implementation_id: 'aep_impl_61_other' },
        }),
      ]),
    ).toBe(true);
  });

  it('failed / rejected / cancelled invite a re-request', () => {
    expect(canReRequest(request({ status: 'approved', run_status: 'failed' }))).toBe(true);
    expect(canReRequest(request({ status: 'rejected' }))).toBe(true);
    expect(canReRequest(request({ status: 'cancelled' }))).toBe(true);
    expect(canReRequest(request({ status: 'approved', run_status: 'completed' }))).toBe(false);
    expect(canReRequest(request())).toBe(false);
  });
});

describe('matchesDeployRequestFilter', () => {
  const failed = request({ status: 'approved', run_status: 'failed' });
  const healed = request({ status: 'approved', run_status: 'completed' });
  const awaiting = request({ status: 'approved' });

  it('derived filters see through the approved status', () => {
    expect(matchesDeployRequestFilter(failed, 'failed')).toBe(true);
    expect(matchesDeployRequestFilter(healed, 'failed')).toBe(false);
    expect(matchesDeployRequestFilter(healed, 'completed')).toBe(true);
    expect(matchesDeployRequestFilter(awaiting, 'awaiting_run')).toBe(true);
    expect(matchesDeployRequestFilter(failed, 'awaiting_run')).toBe(false);
  });

  it('raw filters keep working', () => {
    expect(matchesDeployRequestFilter(request(), 'pending')).toBe(true);
    expect(matchesDeployRequestFilter(failed, 'approved')).toBe(true);
    expect(matchesDeployRequestFilter(request(), 'all')).toBe(true);
  });
});

describe('characterization: completed heal without proof metadata stays success tone', () => {
  it('approved + completed run is Healed (not Verified)', () => {
    const healed = describeDeployRequest(
      request({
        status: 'approved',
        implementation_id: 'impl_1',
        run_status: 'completed',
        run_completed_at: '2026-07-11T11:00:00+00:00',
      }),
    );
    expect(healed.tone).toBe('success');
    expect(healed.label).toMatch(/^Healed at /);
    expect(healed.label.toLowerCase()).not.toContain('verified');
  });
});

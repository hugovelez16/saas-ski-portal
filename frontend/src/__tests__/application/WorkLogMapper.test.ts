import { describe, it, expect } from 'vitest';
import { WorkLogMapper } from '../../application/mappers/WorkLogMapper';

describe('WorkLogMapper', () => {
  it('maps API DTO to Domain Entity with Money Value Objects', () => {
    const apiDto = {
      id: 'log-123',
      user_id: 'usr-1',
      company_id: 'comp-1',
      type: 'clase_esqui',
      start_date: '2026-03-15',
      end_date: '2026-03-15',
      start_time: '09:00:00',
      end_time: '11:00:00',
      duration: 2,
      gross_amount: 80.0,
      net_amount: 68.0,
      extra_data: { group_id: 'g-99' },
    };

    const domain = WorkLogMapper.toDomain(apiDto);
    expect(domain.id).toBe('log-123');
    expect(domain.userId).toBe('usr-1');
    expect(domain.grossAmount.amount).toBe(80.0);
    expect(domain.netAmount.amount).toBe(68.0);
    expect(domain.durationHours).toBe(2);
    expect(domain.groupId).toBe('g-99');
  });
});

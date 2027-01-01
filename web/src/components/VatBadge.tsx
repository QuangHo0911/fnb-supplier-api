import { getVatBadgeMeta } from '../lib/format';
import type { VatBasis } from '../lib/types';

export function VatBadge({ basis, vatRate }: { basis: VatBasis; vatRate: number | null }) {
  const meta = getVatBadgeMeta(basis, vatRate);
  return <span className={`badge badge-${meta.tone}`}>{meta.label}</span>;
}

export function ReviewBadge({ status }: { status: 'approved' | 'pending_review' }) {
  if (status === 'approved') return null;
  return <span className="badge badge-unk">Chờ duyệt DM</span>;
}

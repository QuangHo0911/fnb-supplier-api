import { AlertTriangle, Inbox, RefreshCw, SearchX } from 'lucide-react';
import type { ReactNode } from 'react';

export function LoadingCards({ count = 6 }: { count?: number }) {
  return (
    <div className="cards-grid" aria-busy="true" aria-label="Đang tải dữ liệu">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="skeleton-card">
          <div className="skeleton-line" style={{ width: '78%', height: 18 }} />
          <div className="skeleton-line" style={{ width: '48%' }} />
          <div className="skeleton-line" style={{ width: '100%', height: 42, borderRadius: 8 }} />
          <div className="skeleton-line" style={{ width: '62%' }} />
        </div>
      ))}
    </div>
  );
}

export function ErrorState({
  title = 'Không tải được dữ liệu từ API',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="state-box" role="alert">
      <div className="state-icon danger">
        <AlertTriangle size={22} aria-hidden="true" />
      </div>
      <h2 className="state-title">{title}</h2>
      <p className="state-desc">{message}</p>
      <button type="button" className="btn btn-primary" onClick={onRetry}>
        <RefreshCw size={15} aria-hidden="true" />
        Thử lại
      </button>
    </div>
  );
}

export function EmptyState({
  kind = 'search',
  title,
  description,
  actions,
}: {
  kind?: 'search' | 'inbox';
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <div className="state-box">
      <div className="state-icon">
        {kind === 'search' ? (
          <SearchX size={22} aria-hidden="true" />
        ) : (
          <Inbox size={22} aria-hidden="true" />
        )}
      </div>
      <h2 className="state-title">{title}</h2>
      <p className="state-desc">{description}</p>
      {actions && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'center' }}>
          {actions}
        </div>
      )}
    </div>
  );
}

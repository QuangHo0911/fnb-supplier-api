import { useState } from 'react';
import { Package } from 'lucide-react';
import { safeHttpUrl } from '../lib/format';

interface Props {
  src?: string | null;
  alt: string;
  size?: 'sm' | 'md' | 'lg';
}

export function ProductThumb({ src, alt, size = 'md' }: Props) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const safeSrc = safeHttpUrl(src);
  const showImage = Boolean(safeSrc) && failedSrc !== safeSrc;

  return (
    <div
      className={`prod-thumb prod-thumb-${size}${showImage ? '' : ' is-fallback'}`}
      title={showImage ? alt : 'Chưa có ảnh sản phẩm từ nguồn'}
    >
      {showImage ? (
        <img
          src={safeSrc!}
          alt={alt}
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onError={() => setFailedSrc(safeSrc)}
        />
      ) : (
        <Package
          size={size === 'lg' ? 26 : size === 'sm' ? 18 : 22}
          aria-hidden="true"
        />
      )}
    </div>
  );
}

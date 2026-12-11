import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { hideFriend } from '../data/api';

export interface FriendMenuTarget {
  wxid: string;
  name: string;
  x: number;
  y: number;
}

interface Props {
  target: FriendMenuTarget | null;
  onClose: () => void;
  onOpen?: (wxid: string) => void;
  onHidden?: (wxid: string) => void;
}

export function FriendContextMenu({ target, onClose, onOpen, onHidden }: Props) {
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!target) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    const onClick = () => onClose();
    window.addEventListener('keydown', onKey);
    window.addEventListener('click', onClick);
    window.addEventListener('scroll', onClick, true);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('click', onClick);
      window.removeEventListener('scroll', onClick, true);
    };
  }, [target, onClose]);

  if (!target) return null;

  const menuW = 216;
  const menuH = onOpen ? 108 : 74;
  const left = Math.max(8, Math.min(target.x, window.innerWidth - menuW - 8));
  const top = Math.max(8, Math.min(target.y, window.innerHeight - menuH - 8));

  const handleHide = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await hideFriend(target.wxid, target.name);
      onClose();
      onHidden?.(target.wxid);
    } finally {
      setBusy(false);
    }
  };

  return createPortal(
    <div
      role="menu"
      onClick={(e) => e.stopPropagation()}
      onContextMenu={(e) => e.preventDefault()}
      style={{
        position: 'fixed',
        left,
        top,
        width: menuW,
        zIndex: 9999,
        background: 'var(--surface-raised, #fffdf9)',
        border: '1px solid var(--border-subtle, rgba(0,0,0,0.12))',
        borderRadius: 10,
        boxShadow: '0 10px 30px rgba(0, 0, 0, 0.16)',
        padding: 6,
        display: 'flex',
        flexDirection: 'column',
        gap: 2,
      }}
    >
      <div
        style={{
          padding: '4px 10px 6px',
          fontSize: 11.5,
          color: 'var(--text-muted, #78716c)',
          borderBottom: '1px solid var(--border-subtle, rgba(0,0,0,0.08))',
          marginBottom: 2,
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          whiteSpace: 'nowrap',
        }}
      >
        {target.name}
      </div>
      {onOpen && (
        <button
          type="button"
          role="menuitem"
          onClick={() => {
            const id = target.wxid;
            onClose();
            onOpen(id);
          }}
          style={{
            textAlign: 'left',
            padding: '7px 10px',
            borderRadius: 7,
            border: 'none',
            background: 'transparent',
            color: 'var(--text-primary, #1c1917)',
            fontSize: 13,
            cursor: 'pointer',
          }}
          onMouseEnter={(e) => { e.currentTarget.style.background = 'var(--surface-sunken, rgba(0,0,0,0.05))'; }}
          onMouseLeave={(e) => { e.currentTarget.style.background = 'transparent'; }}
        >
          打开好友详情
        </button>
      )}
      <button
        type="button"
        role="menuitem"
        disabled={busy}
        onClick={() => void handleHide()}
        style={{
          textAlign: 'left',
          padding: '7px 10px',
          borderRadius: 7,
          border: 'none',
          background: 'transparent',
          color: '#dc2626',
          fontSize: 13,
          fontWeight: 500,
          cursor: busy ? 'wait' : 'pointer',
          opacity: busy ? 0.6 : 1,
        }}
        onMouseEnter={(e) => { e.currentTarget.style.background = 'rgba(220, 38, 38, 0.08)'; }}
        onMouseLeave={(e) => { e.currentTarget.style.background = 'transparent'; }}
      >
        {busy ? '正在隐藏并重排…' : '隐藏此人（不参与排名）'}
      </button>
    </div>,
    document.body,
  );
}

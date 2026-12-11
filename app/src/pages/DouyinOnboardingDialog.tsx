import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { API_BASE, getAllFriends } from '../data/api';
import type { Friend } from '../data/types';
import { matchesPinyin } from '../utils/pinyin';

interface DouyinPeer {
  peer_id: string;
  peer_name: string;
  total_msgs: number;
  video_shares_total: number;
  videos_per_week: number;
  days_since_last: number;
  max_streak_days?: number;
  has_spark?: boolean;
  is_frequent?: boolean;
  included: boolean;
  bound_wxid: string;
  douyin_score: number;
}

interface DouyinStatus {
  ok: boolean;
  has_cookie: boolean;
  peer_count: number;
  included_count: number;
  total_msgs: number;
  total_videos: number;
  peers: DouyinPeer[];
  mapping: Record<string, string>;
  chats_dir: string;
  updated_at?: string | null;
}

interface DiscoveredConv {
  nickname: string;
  name: string;
  time: string;
  preview: string;
}

function WeChatFriendPicker({
  wxFriends,
  boundWxid,
  onSelect,
}: {
  wxFriends: Friend[];
  boundWxid: string;
  onSelect: (wxid: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const [rect, setRect] = useState<{ top: number; right: number } | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const boundFriend = useMemo(
    () => wxFriends.find((f) => f.id === boundWxid) || null,
    [wxFriends, boundWxid],
  );
  const matches = useMemo(() => {
    const kw = q.trim();
    if (!kw) return wxFriends.slice(0, 40);
    return wxFriends
      .filter((f) => matchesPinyin(f.name, kw) || f.id.toLowerCase().includes(kw.toLowerCase()))
      .slice(0, 50);
  }, [wxFriends, q]);

  function openPicker() {
    setOpen(true);
    window.setTimeout(() => {
      if (inputRef.current) {
        const r = inputRef.current.getBoundingClientRect();
        setRect({ top: r.bottom + 4, right: Math.max(12, window.innerWidth - r.right) });
        inputRef.current.focus();
      }
    }, 0);
  }

  useEffect(() => {
    if (!open || !inputRef.current) return;
    const update = () => {
      if (!inputRef.current) return;
      const r = inputRef.current.getBoundingClientRect();
      setRect({ top: Math.min(r.bottom + 4, window.innerHeight - 230), right: Math.max(12, window.innerWidth - r.right) });
    };
    update();
    window.addEventListener('scroll', update, true);
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', update, true);
      window.removeEventListener('resize', update);
    };
  }, [open]);

  if (boundWxid && !open) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexShrink: 0 }}>
        <button
          type="button"
          onClick={() => { setQ(''); openPicker(); }}
          title="点击搜索更换对应微信好友"
          style={{
            maxWidth: 168, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
            padding: '5px 8px', borderRadius: 8, fontSize: 12, cursor: 'pointer',
            border: '1px solid var(--accent-border)', background: 'var(--accent-soft)',
            color: 'var(--accent-text)', fontWeight: 600,
          }}
        >
          微信：{boundFriend ? boundFriend.name : boundWxid}
        </button>
        <button
          type="button"
          onClick={() => onSelect('')}
          title="取消对应微信（改为独立节点）"
          style={{
            all: 'unset', cursor: 'pointer', padding: '3px 6px', borderRadius: 6,
            fontSize: 11, color: 'var(--text-muted)', border: '1px solid var(--border-subtle)',
          }}
        >
          ✕
        </button>
      </div>
    );
  }

  return (
    <div style={{ position: 'relative', width: 215, flexShrink: 0 }}>
      <input
        ref={inputRef}
        value={q}
        onFocus={openPicker}
        onBlur={() => window.setTimeout(() => setOpen(false), 180)}
        onChange={(e) => { setQ(e.target.value); if (!open) openPicker(); }}
        placeholder={`🔍 搜索微信名/首字母（共${wxFriends.length}人）`}
        style={{
          width: '100%', boxSizing: 'border-box', padding: '5px 8px', borderRadius: 8, fontSize: 12,
          border: '1px solid var(--border-default)', background: 'var(--surface-page)',
          color: 'var(--text-primary)',
        }}
      />
      {open && rect && createPortal(
        <div style={{
          position: 'fixed', top: rect.top, right: rect.right, width: 260, maxHeight: 220,
          overflowY: 'auto', zIndex: 99999, borderRadius: 10,
          background: 'var(--surface-card)', border: '1px solid var(--border-default)',
          boxShadow: 'var(--shadow-lg)', fontFamily: 'var(--et-sans)', color: 'var(--text-primary)',
        }}>
          <div
            onMouseDown={(e) => { e.preventDefault(); setOpen(false); setQ(''); onSelect(''); }}
            style={{
              padding: '7px 10px', fontSize: 11.5, cursor: 'pointer',
              color: 'var(--text-muted)', borderBottom: '1px solid var(--border-subtle)',
            }}
          >
            不对应微信（作为独立抖音节点）
          </div>
          {matches.length > 0 ? matches.map((wf) => (
            <div
              key={wf.id}
              onMouseDown={(e) => { e.preventDefault(); setOpen(false); setQ(''); onSelect(wf.id); }}
              style={{
                padding: '7px 10px', fontSize: 12.5, cursor: 'pointer',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6,
                borderBottom: '1px solid var(--border-subtle)',
              }}
            >
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{wf.name}</span>
              <span style={{ fontSize: 10.5, color: 'var(--text-faint)', flexShrink: 0 }}>{wf.count}条</span>
            </div>
          )) : (
            <div style={{ padding: '10px', fontSize: 12, color: 'var(--text-faint)' }}>
              未找到包含「{q}」的微信好友
            </div>
          )}
        </div>,
        document.body,
      )}
    </div>
  );
}

export function DouyinOnboardingDialog({
  open,
  onClose,
  onDone,
}: {
  open: boolean;
  onClose: () => void;
  onDone: () => void;
}) {
  const [status, setStatus] = useState<DouyinStatus | null>(null);
  const [syncState, setSyncState] = useState<{
    running: boolean;
    stage: string;
    message: string;
    error?: string | null;
    log_tail?: string[];
    has_profile?: boolean;
  } | null>(null);
  const [convs, setConvs] = useState<DiscoveredConv[]>([]);
  const [checkedNames, setCheckedNames] = useState<Set<string>>(new Set());
  const [convSearch, setConvSearch] = useState('');
  const [wxFriends, setWxFriends] = useState<Friend[]>([]);
  const [importPath, setImportPath] = useState('');
  const [search, setSearch] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refresh() {
    try {
      const [r1, r2, r3] = await Promise.all([
        fetch(`${API_BASE}/api/douyin/status`),
        fetch(`${API_BASE}/api/douyin/sync-status`),
        fetch(`${API_BASE}/api/douyin/conversations`),
      ]);
      const [d1, d2, d3] = await Promise.all([r1.json(), r2.json(), r3.json()]);
      if (d1?.ok) setStatus(d1);
      if (d2?.ok) setSyncState(d2);
      if (d3?.ok && Array.isArray(d3.items)) setConvs(d3.items);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    if (open) {
      setMsg(null);
      setErr(null);
      refresh();
      getAllFriends({ kind: 'private' })
        .then((list) => setWxFriends(list))
        .catch(() => setWxFriends([]));
    }
  }, [open]);

  // Poll live progress while running; auto-refresh conversations & peers when finished
  useEffect(() => {
    if (!open || !syncState?.running) return;
    const timer = window.setInterval(async () => {
      try {
        const r = await fetch(`${API_BASE}/api/douyin/sync-status`);
        const d = await r.json();
        if (d?.ok) {
          setSyncState(d);
          if (!d.running) {
            await refresh();
          }
        }
      } catch {
        // ignore
      }
    }, 1800);
    return () => window.clearInterval(timer);
  }, [open, syncState?.running]);

  const filteredConvs = useMemo(() => {
    const q = convSearch.trim();
    if (!q) return convs;
    return convs.filter((c) => {
      const nm = c.nickname || c.name || '';
      return matchesPinyin(nm, q) || matchesPinyin(c.preview, q);
    });
  }, [convs, convSearch]);

  const filteredPeers = useMemo(() => {
    const list = status?.peers || [];
    const q = search.trim();
    if (!q) return list;
    return list.filter((p) => matchesPinyin(p.peer_name, q) || p.peer_id.toLowerCase().includes(q.toLowerCase()));
  }, [status?.peers, search]);

  if (!open) return null;

  function convKey(c: DiscoveredConv): string {
    return (c.nickname || c.name || '').trim();
  }

  function toggleConv(name: string) {
    if (!name) return;
    setCheckedNames((prev) => {
      const next = new Set(prev);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
  }

  function selectAllConvs(all: boolean) {
    if (all) {
      setCheckedNames(new Set(filteredConvs.map(convKey).filter(Boolean)));
    } else {
      setCheckedNames(new Set());
    }
  }

  async function startDiscover(forceLogin = false) {
    setErr(null);
    setMsg(null);
    try {
      const r = await fetch(`${API_BASE}/api/douyin/discover`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force_login: forceLogin }),
      });
      const d = await r.json();
      if (d?.ok) setSyncState(d);
      else setErr(d?.message || d?.error || '读取会话列表失败');
    } catch (e: any) {
      setErr(e?.message || '请求失败');
    }
  }

  async function startScrape(allMode: boolean) {
    setErr(null);
    setMsg(null);
    const names = Array.from(checkedNames);
    if (!allMode && names.length === 0) {
      setErr('请先在上方会话列表中点选至少 1 个聊天或群聊，或点击「全部抓取」。');
      return;
    }
    try {
      const r = await fetch(`${API_BASE}/api/douyin/auto-sync`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          force_login: false,
          selected_names: allMode ? null : names,
        }),
      });
      const d = await r.json();
      if (d?.ok) setSyncState(d);
      else setErr(d?.message || d?.error || '启动抓取失败');
    } catch (e: any) {
      setErr(e?.message || '请求失败');
    }
  }

  async function cancelSync() {
    try {
      const r = await fetch(`${API_BASE}/api/douyin/cancel`, { method: 'POST' });
      const d = await r.json();
      if (d?.ok) setSyncState(d);
    } catch {
      // ignore
    }
  }

  async function doImport() {
    if (!importPath.trim()) return;
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const r = await fetch(`${API_BASE}/api/douyin/import`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: importPath.trim() }),
      });
      const d = await r.json();
      if (d?.ok) {
        setMsg(`已导入 ${d.copied} 个文件，共解析 ${d.peer_count} 位抖音联系人。`);
        await refresh();
      } else {
        setErr(d?.error || '导入失败');
      }
    } catch (e: any) {
      setErr(e?.message || '导入失败');
    } finally {
      setBusy(false);
    }
  }

  async function togglePeer(peerId: string, included: boolean) {
    try {
      await fetch(`${API_BASE}/api/douyin/select`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ peer_id: peerId, included }),
      });
      await refresh();
    } catch {
      // ignore
    }
  }

  async function applyPreset(preset: 'spark_frequent' | 'all' | 'none') {
    if (!status || status.peer_count === 0) {
      setMsg('请先完成抖音抓取或导入聊天记录，再进行关系网筛选。');
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      await fetch(`${API_BASE}/api/douyin/select`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ preset }),
      });
      await refresh();
      const label = preset === 'all' ? '已全选所有已抓取联系人' : preset === 'none' ? '已全部取消勾选' : '已按默认规则勾选「续过火花或常聊」好友';
      setMsg(label);
    } finally {
      setBusy(false);
    }
  }

  async function bindToWxid(peerId: string, wxid: string) {
    try {
      const r = await fetch(`${API_BASE}/api/douyin/bind`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ peer_id: peerId, wxid }),
      });
      const d = await r.json();
      if (d?.ok) {
        setMsg(wxid ? '已对应为同一好友（3D 关系网与档案合并为同一档，分微信/抖音板块展示）。' : '已取消微信对应，将作为独立抖音好友展示。');
        await refresh();
      }
    } catch {
      // ignore
    }
  }

  return (
    <div
      style={{
        position: 'fixed', inset: 0, zIndex: 9999,
        background: 'rgba(0,0,0,0.52)', backdropFilter: 'blur(6px)',
        display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20,
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: '100%', maxWidth: 780, maxHeight: '92vh', overflowY: 'auto',
          borderRadius: 18, padding: '22px 26px',
          background: 'var(--surface-card)', color: 'var(--text-primary)',
          border: '1px solid var(--border-default)', boxShadow: 'var(--shadow-lg)',
          fontFamily: 'var(--et-sans)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <div className="et-eyebrow">多平台融合 · 100% 本地</div>
            <h2 style={{ margin: '4px 0 0', fontSize: 20 }}>🎵 抖音选择性抓取与关系网筛选</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{
              all: 'unset', cursor: 'pointer', fontSize: 18, padding: '4px 10px',
              borderRadius: 8, color: 'var(--text-muted)',
            }}
          >
            ✕
          </button>
        </div>

        {/* Status summary */}
        <div style={{
          display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10, marginTop: 12,
          padding: 12, borderRadius: 12, background: 'var(--surface-sunken)',
        }}>
          <div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>抖音登录状态</div>
            <div style={{ fontSize: 14.5, fontWeight: 600, marginTop: 2 }}>
              {syncState?.has_profile ? '已登录' : '未登录'}
            </div>
          </div>
          <div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>已发现会话 / 已抓取</div>
            <div style={{ fontSize: 14.5, fontWeight: 600, marginTop: 2 }}>
              {convs.length} 会话 · {status?.peer_count ?? 0} 已抓
            </div>
          </div>
          <div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>选入关系网互动</div>
            <div style={{ fontSize: 14.5, fontWeight: 600, marginTop: 2 }}>
              {status?.included_count ?? 0} 人 · {status?.total_videos ?? 0} 视频
            </div>
          </div>
        </div>

        {/* Step 1: Discover conversation list (fast, no messages downloaded) */}
        <div style={{ marginTop: 16 }}>
          <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>
            1. 读取抖音会话名单（只列名字，不下载消息，不占空间）
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <button
              type="button"
              disabled={!!syncState?.running}
              onClick={() => startDiscover(false)}
              style={{
                padding: '8px 15px', borderRadius: 10, border: 'none', cursor: syncState?.running ? 'wait' : 'pointer',
                background: 'var(--accent)', color: '#fff', fontSize: 13, fontWeight: 600,
                opacity: syncState?.running ? 0.7 : 1,
              }}
            >
              {syncState?.running
                ? '正在执行中...'
                : (convs.length > 0 ? '刷新抖音会话名单' : (syncState?.has_profile ? '读取抖音会话名单' : '扫码登录并读取名单'))}
            </button>
            {syncState?.has_profile && !syncState?.running && (
              <button
                type="button"
                onClick={() => startDiscover(true)}
                style={{
                  padding: '8px 12px', borderRadius: 8, cursor: 'pointer', fontSize: 12.5,
                  border: '1px solid var(--border-default)', background: 'var(--surface-raised)',
                  color: 'var(--text-primary)',
                }}
              >
                重新扫码登录
              </button>
            )}
            {syncState?.running && (
              <button
                type="button"
                onClick={cancelSync}
                style={{
                  padding: '8px 12px', borderRadius: 8, cursor: 'pointer', fontSize: 12.5,
                  border: '1px solid rgba(220,38,38,0.4)', background: 'rgba(220,38,38,0.08)',
                  color: '#ef4444',
                }}
              >
                停止
              </button>
            )}
          </div>

          {syncState && syncState.stage !== 'idle' && (
            <div style={{
              marginTop: 10, padding: '10px 12px', borderRadius: 10, fontSize: 12.5,
              background: syncState.stage === 'error' ? 'rgba(220,38,38,0.12)' : 'var(--surface-sunken)',
              color: syncState.stage === 'error' ? '#ef4444' : 'var(--text-primary)',
            }}>
              <div style={{ fontWeight: 600 }}>{syncState.message}</div>
              {syncState.log_tail && syncState.log_tail.length > 0 && (
                <div style={{ marginTop: 6, fontSize: 11, color: 'var(--text-muted)', maxHeight: 68, overflowY: 'auto', fontFamily: 'monospace' }}>
                  {syncState.log_tail.slice(-4).map((line, i) => <div key={i}>{line}</div>)}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Step 2: Pick specific chats/groups to scrape */}
        <div style={{ marginTop: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <div style={{ fontSize: 13, fontWeight: 600 }}>
              2. 点选要抓取的聊天 / 群聊（已选 {checkedNames.size} 个）
            </div>
            <div style={{ display: 'flex', gap: 6 }}>
              <button type="button" disabled={convs.length === 0} onClick={() => selectAllConvs(true)}
                style={{ padding: '4px 10px', borderRadius: 6, fontSize: 11.5, cursor: convs.length ? 'pointer' : 'not-allowed', border: '1px solid var(--border-default)', background: 'var(--surface-raised)', color: 'var(--text-primary)', opacity: convs.length ? 1 : 0.5 }}>
                全选
              </button>
              <button type="button" disabled={convs.length === 0} onClick={() => selectAllConvs(false)}
                style={{ padding: '4px 10px', borderRadius: 6, fontSize: 11.5, cursor: convs.length ? 'pointer' : 'not-allowed', border: '1px solid var(--border-default)', background: 'transparent', color: 'var(--text-muted)', opacity: convs.length ? 1 : 0.5 }}>
                全不选
              </button>
            </div>
          </div>

          {convs.length > 0 ? (
            <>
              <input
                value={convSearch}
                onChange={(e) => setConvSearch(e.target.value)}
                placeholder="搜索好友名或群聊名..."
                style={{
                  width: '100%', boxSizing: 'border-box', marginTop: 8, padding: '7px 10px',
                  borderRadius: 8, fontSize: 12.5, border: '1px solid var(--border-default)',
                  background: 'var(--surface-page)', color: 'var(--text-primary)',
                }}
              />
              <div style={{
                marginTop: 8, maxHeight: 200, overflowY: 'auto',
                border: '1px solid var(--border-default)', borderRadius: 10,
              }}>
                {filteredConvs.map((c, idx) => {
                  const key = convKey(c);
                  const isChecked = checkedNames.has(key);
                  return (
                    <div
                      key={`${key}-${idx}`}
                      onClick={() => toggleConv(key)}
                      style={{
                        display: 'flex', alignItems: 'center', gap: 10, padding: '7px 12px',
                        borderBottom: '1px solid var(--border-subtle)', cursor: 'pointer',
                        background: isChecked ? 'var(--accent-soft)' : 'transparent',
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => {}}
                        style={{ pointerEvents: 'none' }}
                      />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 13, fontWeight: isChecked ? 600 : 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {key || '未命名会话'}
                        </div>
                        {c.preview && (
                          <div style={{ fontSize: 11.5, color: 'var(--text-muted)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {c.preview}
                          </div>
                        )}
                      </div>
                      {c.time && (
                        <span style={{ fontSize: 11, color: 'var(--text-faint)', flexShrink: 0 }}>{c.time}</span>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          ) : (
            <div style={{
              marginTop: 8, padding: '12px', borderRadius: 10, fontSize: 12.5,
              background: 'var(--surface-sunken)', color: 'var(--text-muted)',
            }}>
              先点第 1 步「读取抖音会话名单」，这里会把所有私聊和群聊列出来，点一下名字就能勾选，彻底跳过陌生人。
            </div>
          )}

          <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
            <button
              type="button"
              disabled={!!syncState?.running || checkedNames.size === 0}
              onClick={() => startScrape(false)}
              style={{
                padding: '8px 15px', borderRadius: 10, border: 'none',
                cursor: (syncState?.running || checkedNames.size === 0) ? 'not-allowed' : 'pointer',
                background: 'var(--accent)', color: '#fff', fontSize: 13, fontWeight: 600,
                opacity: (syncState?.running || checkedNames.size === 0) ? 0.55 : 1,
              }}
            >
              仅抓取已勾选的 {checkedNames.size} 个聊天
            </button>
            <button
              type="button"
              disabled={!!syncState?.running}
              onClick={() => startScrape(true)}
              style={{
                padding: '8px 14px', borderRadius: 10, cursor: syncState?.running ? 'not-allowed' : 'pointer',
                fontSize: 12.5, border: '1px solid var(--border-default)',
                background: 'var(--surface-raised)', color: 'var(--text-primary)',
              }}
            >
              全部抓取（全量）
            </button>
          </div>
        </div>

        {/* Step 3: Included peers in Graph + WeChat binding */}
        <div style={{ marginTop: 18 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <div style={{ fontSize: 13, fontWeight: 600 }}>
              3. 已抓取好友：勾选进入关系网 &amp; 对应微信好友
            </div>
            <div style={{ display: 'flex', gap: 6 }}>
              <button type="button" disabled={busy} onClick={() => applyPreset('spark_frequent')}
                style={{ padding: '4px 10px', borderRadius: 6, fontSize: 11.5, cursor: 'pointer', border: '1px solid var(--border-default)', background: 'var(--surface-raised)', color: 'var(--text-primary)' }}>
                仅选火花/常聊
              </button>
              <button type="button" disabled={busy} onClick={() => applyPreset('all')}
                style={{ padding: '4px 10px', borderRadius: 6, fontSize: 11.5, cursor: 'pointer', border: '1px solid var(--border-default)', background: 'transparent', color: 'var(--text-muted)' }}>
                全选
              </button>
              <button type="button" disabled={busy} onClick={() => applyPreset('none')}
                style={{ padding: '4px 10px', borderRadius: 6, fontSize: 11.5, cursor: 'pointer', border: '1px solid var(--border-default)', background: 'transparent', color: 'var(--text-muted)' }}>
                全不选
              </button>
            </div>
          </div>

          {(status?.peers?.length || 0) > 0 ? (
            <>
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="搜索已抓取的抖音好友..."
                style={{
                  width: '100%', boxSizing: 'border-box', marginTop: 8, padding: '7px 10px',
                  borderRadius: 8, fontSize: 12.5, border: '1px solid var(--border-default)',
                  background: 'var(--surface-page)', color: 'var(--text-primary)',
                }}
              />
              <div style={{
                marginTop: 8, maxHeight: 220, overflowY: 'auto',
                border: '1px solid var(--border-default)', borderRadius: 10,
              }}>
                {filteredPeers.map((p) => (
                  <div
                    key={p.peer_id}
                    style={{
                      display: 'flex', alignItems: 'center', gap: 10, padding: '8px 12px',
                      borderBottom: '1px solid var(--border-subtle)',
                      opacity: p.included ? 1 : 0.55,
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={!!p.included}
                      onChange={(e) => togglePeer(p.peer_id, e.target.checked)}
                    />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 13, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                        <span>{p.peer_name}</span>
                        {p.has_spark && (
                          <span style={{ fontSize: 10.5, padding: '1px 6px', borderRadius: 999, background: 'rgba(255,107,71,0.16)', color: '#ff6b47' }}>
                            🔥 火花{p.max_streak_days ? ` ${p.max_streak_days}天` : ''}
                          </span>
                        )}
                      </div>
                      <div style={{ fontSize: 11.5, color: 'var(--text-muted)', marginTop: 2 }}>
                        {p.total_msgs} 条私信 · 互发 {p.video_shares_total} 视频（{p.videos_per_week}/周）
                      </div>
                    </div>
                    <WeChatFriendPicker
                      wxFriends={wxFriends}
                      boundWxid={p.bound_wxid || ''}
                      onSelect={(wxid) => bindToWxid(p.peer_id, wxid)}
                    />
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div style={{
              marginTop: 8, padding: '10px 12px', borderRadius: 10, fontSize: 12,
              background: 'var(--surface-sunken)', color: 'var(--text-muted)',
            }}>
              完成第 2 步抓取后，这里会自动显示已抓取好友并支持下拉对应微信好友。
            </div>
          )}

          {/* Optional manual file import */}
          <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
            <input
              value={importPath}
              onChange={(e) => setImportPath(e.target.value)}
              placeholder="可选：手动导入已有导出文件/目录路径（JSON / JSONL / SQLite）"
              style={{
                flex: 1, padding: '7px 10px', borderRadius: 8, fontSize: 12,
                border: '1px solid var(--border-default)', background: 'var(--surface-page)',
                color: 'var(--text-primary)',
              }}
            />
            <button
              type="button"
              disabled={busy || !importPath.trim()}
              onClick={doImport}
              style={{
                padding: '7px 12px', borderRadius: 8, cursor: 'pointer', fontSize: 12,
                border: '1px solid var(--border-default)', background: 'var(--surface-raised)',
                color: 'var(--text-primary)',
              }}
            >
              导入
            </button>
          </div>
        </div>

        {msg && (
          <div style={{ marginTop: 12, padding: '8px 12px', borderRadius: 8, fontSize: 12.5, background: 'var(--accent-soft)', color: 'var(--accent-text)' }}>
            {msg}
          </div>
        )}
        {err && (
          <div style={{ marginTop: 12, padding: '8px 12px', borderRadius: 8, fontSize: 12.5, background: 'rgba(220,38,38,0.12)', color: '#ef4444' }}>
            {err}
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 16 }}>
          <button
            type="button"
            onClick={onClose}
            style={{
              padding: '8px 14px', borderRadius: 8, cursor: 'pointer', fontSize: 13,
              border: '1px solid var(--border-default)', background: 'transparent', color: 'var(--text-primary)',
            }}
          >
            关闭
          </button>
          <button
            type="button"
            onClick={() => { onDone(); window.location.reload(); }}
            style={{
              padding: '8px 16px', borderRadius: 8, cursor: 'pointer', fontSize: 13, fontWeight: 600,
              border: 'none', background: 'var(--accent)', color: '#fff',
            }}
          >
            应用并刷新关系网
          </button>
        </div>
      </div>
    </div>
  );
}

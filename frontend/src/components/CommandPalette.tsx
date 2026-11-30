import { useEffect, useMemo, useRef, useState } from 'react';
import { Modal } from './ui';

export interface PaletteCommand {
  id: string;
  label: string;
  hint: string;
  icon: string;
  run: () => void;
}

export function CommandPalette({
  commands,
  onClose,
}: {
  commands: PaletteCommand[];
  onClose: () => void;
}) {
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((c) => `${c.label} ${c.hint}`.toLowerCase().includes(q));
  }, [commands, query]);

  useEffect(() => { setSelected(0); }, [query]);
  useEffect(() => { inputRef.current?.focus(); }, []);

  function execute(command?: PaletteCommand) {
    if (!command) return;
    onClose();
    command.run();
  }

  return (
    <Modal title="Command palette" onClose={onClose}>
      <input
        ref={inputRef}
        className="input"
        placeholder="Type a command…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') {
            e.preventDefault();
            setSelected((s) => Math.min(s + 1, filtered.length - 1));
          } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            setSelected((s) => Math.max(s - 1, 0));
          } else if (e.key === 'Enter') {
            e.preventDefault();
            execute(filtered[selected]);
          } else if (e.key === 'Escape') {
            onClose();
          }
        }}
        aria-label="Command search"
      />
      <div className="card" style={{ marginTop: 12, padding: 6 }} role="listbox" aria-label="Commands">
        {filtered.length === 0 && <div className="small muted center" style={{ padding: 18 }}>No commands found</div>}
        {filtered.map((command, index) => (
          <button
            key={command.id}
            role="option"
            aria-selected={index === selected}
            className="row"
            style={{
              width: '100%', textAlign: 'left', padding: '9px 10px', borderRadius: 10,
              background: index === selected ? 'var(--surface-3)' : 'transparent',
            }}
            onMouseEnter={() => setSelected(index)}
            onClick={() => execute(command)}
          >
            <span style={{ fontSize: 17, width: 24 }}>{command.icon}</span>
            <span className="grow" style={{ minWidth: 0 }}>
              <span className="small bold">{command.label}</span>
              <span className="tiny muted" style={{ display: 'block' }}>{command.hint}</span>
            </span>
          </button>
        ))}
      </div>
      <p className="tiny muted center" style={{ marginTop: 10 }}>↑↓ navigate · Enter select · Esc close</p>
    </Modal>
  );
}

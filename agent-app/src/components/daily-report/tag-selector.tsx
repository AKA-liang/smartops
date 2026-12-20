"use client";

import { useState, useEffect } from "react";
import { Tag, Plus, X } from "lucide-react";

interface TagItem {
  id: number;
  name: string;
  color: string;
}

interface TagSelectorProps {
  selected: string[];
  onChange: (tags: string[]) => void;
  compact?: boolean;
}

export function TagSelector({ selected, onChange, compact }: TagSelectorProps) {
  const [tags, setTags] = useState<TagItem[]>([]);
  const [inputOpen, setInputOpen] = useState(false);
  const [newName, setNewName] = useState("");

  useEffect(() => {
    fetch("/api/tags")
      .then((r) => r.json())
      .then((data) => setTags(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, []);

  const toggle = (name: string) => {
    if (selected.includes(name)) {
      onChange(selected.filter((t) => t !== name));
    } else {
      onChange([...selected, name]);
    }
  };

  const createTag = async () => {
    const name = newName.trim();
    if (!name || tags.some((t) => t.name === name)) return;
    try {
      const r = await fetch("/api/tags", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, color: `#${Math.floor(Math.random() * 0xffffff).toString(16).padStart(6, "0")}` }),
      });
      const created = await r.json();
      setTags((prev) => [...prev, { id: created.id, name, color: created.color || "#6366f1" }]);
      onChange([...selected, name]);
    } catch { /* ignore */ }
    setNewName("");
    setInputOpen(false);
  };

  return (
    <div className="flex flex-wrap items-center gap-1">
      {tags.map((t) => {
        const active = selected.includes(t.name);
        return (
          <button
            key={t.id}
            onClick={() => toggle(t.name)}
            className={`inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full text-[10px] transition-colors ${
              active
                ? "ring-1 ring-offset-0 font-medium"
                : "opacity-50 hover:opacity-80"
            }`}
            style={{
              backgroundColor: active ? `${t.color}20` : "transparent",
              color: active ? t.color : undefined,
              borderColor: active ? t.color : undefined,
              border: active ? `1px solid ${t.color}40` : "1px solid transparent",
            }}
          >
            <Tag className="size-2.5" />
            {t.name}
          </button>
        );
      })}
      {!compact && (
        <>
          {inputOpen ? (
            <span className="inline-flex items-center gap-0.5">
              <input
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") createTag(); if (e.key === "Escape") { setInputOpen(false); setNewName(""); } }}
                placeholder="新标签..."
                className="h-5 w-16 text-[10px] rounded border border-border/50 bg-muted/20 px-1 focus:outline-none"
                autoFocus
              />
              <button onClick={createTag} className="text-green-500"><Plus className="size-2.5" /></button>
              <button onClick={() => { setInputOpen(false); setNewName(""); }} className="text-muted-foreground"><X className="size-2.5" /></button>
            </span>
          ) : (
            <button onClick={() => setInputOpen(true)} className="inline-flex items-center gap-0.5 text-[10px] text-muted-foreground hover:text-foreground transition-colors">
              <Plus className="size-2.5" /> 添加
            </button>
          )}
        </>
      )}
    </div>
  );
}

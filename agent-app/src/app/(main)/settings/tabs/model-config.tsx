"use client";

import { useState, useEffect } from "react";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { getToken } from "@/lib/auth";

type ConfigData = Record<string, string>;

export function ModelConfigTab() {
  const [configs, setConfigs] = useState<ConfigData>({});
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    fetch("/api/admin/config", { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => r.json())
      .then(setConfigs);
  }, []);

  const update = (key: string, value: string) => {
    setConfigs((prev) => ({ ...prev, [key]: value }));
  };

  const save = async () => {
    setSaving(true);
    await fetch("/api/admin/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
      body: JSON.stringify(configs),
    });
    setSaving(false);
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  const fields = [
    { key: "llm_model", label: "LLM 模型名称" },
    { key: "embed_model", label: "Embedding 模型名称" },
    { key: "ark_api_key", label: "火山引擎 API Key", type: "password" },
    { key: "minimax_api_key", label: "MiniMax API Key", type: "password" },
    { key: "daily_budget_cny", label: "每日费用预算 (元)" },
    { key: "rate_limit_per_min", label: "用户速率限制 (次/分钟)" },
    { key: "circuit_threshold", label: "熔断阈值 (慢查询次数/分钟)" },
  ];

  return (
    <div className="max-w-xl space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>模型与接口配置</CardTitle>
          <CardDescription>修改配置后即时生效，无需重启服务</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {fields.map((f) => (
            <div key={f.key}>
              <label className="text-sm font-medium text-foreground">{f.label}</label>
              <Input
                type={f.type || "text"}
                value={configs[f.key] || ""}
                onChange={(e) => update(f.key, e.target.value)}
                className="mt-1.5"
              />
            </div>
          ))}

          <button
            onClick={save}
            disabled={saving}
            className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50 transition-colors"
          >
            {saving ? "保存中..." : saved ? "已保存" : "保存配置"}
          </button>
        </CardContent>
      </Card>
    </div>
  );
}

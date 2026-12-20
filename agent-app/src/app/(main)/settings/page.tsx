"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Tabs } from "@/components/ui/tabs";
import { getUser, getUserRole } from "@/lib/auth";
import { ModelConfigTab } from "./tabs/model-config";
import { PromptEditorTab } from "./tabs/prompt-editor";
import { UserManagementTab } from "./tabs/user-management";
import { AuditLogTab } from "./tabs/audit-log";
import { FeedbackManagementTab } from "./tabs/feedback-mgmt";
import { LogCenterTab } from "./tabs/log-center";
import { BroadcastManagementTab } from "./tabs/broadcast-mgmt";

const tabs = [
  { key: "model", label: "模型配置" },
  { key: "prompt", label: "系统提示词" },
  { key: "users", label: "用户管理" },
  { key: "audit", label: "审计日志" },
  { key: "feedback", label: "问题反馈" },
  { key: "broadcast", label: "全局广播" },
  { key: "logs", label: "日志中心" },
];

export default function SettingsPage() {
  const [active, setActive] = useState("model");
  const [checking, setChecking] = useState(true);
  const router = useRouter();

  useEffect(() => {
    const role = getUserRole();
    if (role === "admin" || role === "superadmin") {
      setChecking(false);
      return;
    }
    getUser().then((u) => {
      if (!u || (u.role !== "admin" && u.role !== "superadmin")) {
        router.push("/chat");
      } else {
        setChecking(false);
      }
    });
  }, [router]);

  if (checking) {
    return <div className="flex h-full items-center justify-center text-muted-foreground">加载中...</div>;
  }

  return (
    <div className="flex h-full flex-col">
      <Tabs tabs={tabs} active={active} onChange={setActive} className="px-6" />
      <div className="flex-1 overflow-auto p-6">
        {active === "model" && <ModelConfigTab />}
        {active === "prompt" && <PromptEditorTab />}
        {active === "users" && <UserManagementTab />}
        {active === "audit" && <AuditLogTab />}
        {active === "feedback" && <FeedbackManagementTab />}
        {active === "broadcast" && <BroadcastManagementTab />}
        {active === "logs" && <LogCenterTab />}
      </div>
    </div>
  );
}

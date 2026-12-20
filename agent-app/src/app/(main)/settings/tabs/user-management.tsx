"use client";

import { useState, useEffect } from "react";
import { Table } from "@/components/ui/table";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { getToken } from "@/lib/auth";

type UserRow = { id: string; username: string; displayName: string; role: string; createdAt: string };

export function UserManagementTab() {
  const [users, setUsers] = useState<UserRow[]>([]);
  const [showDialog, setShowDialog] = useState(false);
  const [editUser, setEditUser] = useState<UserRow | null>(null);
  const [form, setForm] = useState({ username: "", displayName: "", password: "", role: "purchaser" });
  const [saving, setSaving] = useState(false);

  const load = async () => {
    const r = await fetch("/api/admin/users", { headers: { Authorization: `Bearer ${getToken()}` } });
    setUsers(await r.json());
  };

  useEffect(() => { load(); }, []);

  const openCreate = () => {
    setEditUser(null);
    setForm({ username: "", displayName: "", password: "", role: "purchaser" });
    setShowDialog(true);
  };

  const openEdit = (u: UserRow) => {
    setEditUser(u);
    setForm({ username: u.username, displayName: u.displayName, password: "", role: u.role });
    setShowDialog(true);
  };

  const handleSave = async () => {
    setSaving(true);
    const method = editUser ? "PUT" : "POST";
    const url = editUser ? `/api/admin/users/${editUser.id}` : "/api/admin/users";
    await fetch(url, {
      method,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
      body: JSON.stringify(form),
    });
    setSaving(false);
    setShowDialog(false);
    load();
  };

  const handleDelete = async (id: string) => {
    if (!confirm("确定删除该用户？")) return;
    await fetch(`/api/admin/users/${id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${getToken()}` },
    });
    load();
  };

  const columns = [
    { key: "username", header: "用户名" },
    { key: "displayName", header: "显示名" },
    {
      key: "role",
      header: "角色",
      render: (row: UserRow) => (
        <Badge variant={row.role === "admin" ? "warning" : "default"}>
          {row.role === "admin" ? "管理员" : "员工"}
        </Badge>
      ),
    },
    {
      key: "createdAt",
      header: "创建时间",
      render: (row: UserRow) => new Date(row.createdAt).toLocaleDateString("zh-CN"),
    },
    {
      key: "actions",
      header: "操作",
      render: (row: UserRow) => (
        <div className="flex gap-2">
          <button onClick={() => openEdit(row)} className="text-xs text-muted-foreground hover:text-foreground">编辑</button>
          <button onClick={() => handleDelete(row.id)} className="text-xs text-destructive hover:underline">删除</button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-foreground">用户列表（共 {users.length} 人）</h3>
        <button onClick={openCreate} className="rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:bg-primary/90">新增用户</button>
      </div>

      <Table columns={columns} data={users} />

      <Dialog open={showDialog} onClose={() => setShowDialog(false)} title={editUser ? "编辑用户" : "新增用户"}>
        <div className="space-y-4">
          <div>
            <label className="text-sm font-medium">用户名</label>
            <Input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} className="mt-1.5" disabled={!!editUser} />
          </div>
          <div>
            <label className="text-sm font-medium">显示名</label>
            <Input value={form.displayName} onChange={(e) => setForm({ ...form, displayName: e.target.value })} className="mt-1.5" />
          </div>
          <div>
            <label className="text-sm font-medium">密码 {editUser && "(留空则不修改)"}</label>
            <Input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="mt-1.5" placeholder={editUser ? "留空不修改" : "请输入密码"} />
          </div>
          <div>
            <label className="text-sm font-medium">角色</label>
            <Select value={form.role} onChange={(v) => setForm({ ...form, role: v })} options={[{ value: "purchaser", label: "员工" }, { value: "admin", label: "管理员" }]} className="mt-1.5" />
          </div>
          <button onClick={handleSave} disabled={saving || !form.username || (!editUser && !form.password)} className="w-full rounded-lg bg-primary py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50">
            {saving ? "保存中..." : "保存"}
          </button>
        </div>
      </Dialog>
    </div>
  );
}

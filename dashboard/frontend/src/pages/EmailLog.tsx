import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Table, Tag, Input, Select, Space, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";
import { fetchEmails, type EmailSummary } from "../api";

const { Title } = Typography;

const statusColors: Record<string, string> = {
  processed: "green",
  skipped: "default",
  error: "red",
};

const levelColors: Record<number, string> = {
  1: "blue",
  2: "orange",
  3: "red",
};

const levelLabels: Record<number, string> = {
  1: "Авто",
  2: "Уведомл.",
  3: "Менеджер",
};

export default function EmailLog() {
  const navigate = useNavigate();
  const [data, setData] = useState<EmailSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string | undefined>();
  const [levelFilter, setLevelFilter] = useState<number | undefined>();

  const load = async (p: number) => {
    setLoading(true);
    try {
      const params: Record<string, string | number> = { page: p, page_size: 50 };
      if (search) params.search = search;
      if (statusFilter) params.status = statusFilter;
      if (levelFilter !== undefined) params.escalation_level = levelFilter;
      const res = await fetchEmails(params);
      setData(res.items);
      setTotal(res.total);
    } catch {
      // handled by api.ts
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(page);
  }, [page, search, statusFilter, levelFilter]);

  const columns: ColumnsType<EmailSummary> = [
    {
      title: "Дата",
      dataIndex: "processed_at",
      width: 140,
      render: (v) => (v ? dayjs(v).format("DD.MM.YY HH:mm") : "—"),
    },
    {
      title: "От",
      dataIndex: "from_email",
      width: 200,
      ellipsis: true,
      render: (_, r) => (
        <span>
          {r.from_name ? <strong>{r.from_name}</strong> : r.from_email}
          {r.company && <div style={{ fontSize: 12, color: "#888" }}>{r.company}</div>}
        </span>
      ),
    },
    { title: "Тема", dataIndex: "subject", ellipsis: true },
    {
      title: "Шаблон",
      dataIndex: "template_name",
      width: 180,
      ellipsis: true,
      render: (v) => v || "—",
    },
    {
      title: "Уровень",
      dataIndex: "escalation_level",
      width: 100,
      render: (v) =>
        v != null ? (
          <Tag color={levelColors[v]}>{levelLabels[v] || v}</Tag>
        ) : (
          "—"
        ),
    },
    {
      title: "Статус",
      dataIndex: "status",
      width: 100,
      render: (v) => <Tag color={statusColors[v] || "default"}>{v}</Tag>,
    },
    {
      title: "AI %",
      dataIndex: "confidence",
      width: 70,
      render: (v) => (v != null ? `${(v * 100).toFixed(0)}%` : "—"),
    },
  ];

  return (
    <div>
      <Title level={3}>Обработанные письма</Title>
      <Space style={{ marginBottom: 16 }} wrap>
        <Input.Search
          placeholder="Поиск по теме, email, компании"
          allowClear
          onSearch={setSearch}
          style={{ width: 300 }}
        />
        <Select
          placeholder="Статус"
          allowClear
          style={{ width: 140 }}
          onChange={setStatusFilter}
          options={[
            { value: "processed", label: "Обработано" },
            { value: "skipped", label: "Пропущено" },
            { value: "error", label: "Ошибка" },
          ]}
        />
        <Select
          placeholder="Уровень"
          allowClear
          style={{ width: 140 }}
          onChange={setLevelFilter}
          options={[
            { value: 1, label: "1 — Авто" },
            { value: 2, label: "2 — Уведомл." },
            { value: 3, label: "3 — Менеджер" },
          ]}
        />
      </Space>
      <Table
        rowKey="id"
        columns={columns}
        dataSource={data}
        loading={loading}
        pagination={{
          current: page,
          total,
          pageSize: 50,
          onChange: setPage,
          showTotal: (t) => `Всего: ${t}`,
        }}
        onRow={(record) => ({
          onClick: () => navigate(`/emails/${record.id}`),
          style: { cursor: "pointer" },
        })}
        size="middle"
      />
    </div>
  );
}

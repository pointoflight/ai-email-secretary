import React, { useEffect, useState } from "react";
import { Card, Statistic, Row, Col, Table, Typography, Select, Space } from "antd";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
} from "recharts";
import { fetchStats, fetchDailyStats, type OverviewStats, type DailyPoint } from "../api";

const { Title } = Typography;

const COLORS = ["#1677ff", "#faad14", "#f5222d", "#52c41a", "#722ed1"];

export default function Stats() {
  const [stats, setStats] = useState<OverviewStats | null>(null);
  const [daily, setDaily] = useState<DailyPoint[]>([]);
  const [days, setDays] = useState(30);

  useEffect(() => {
    fetchStats(days).then(setStats);
    fetchDailyStats(days).then(setDaily);
  }, [days]);

  if (!stats) return null;

  const pieData = Object.entries(stats.escalation_breakdown).map(([k, v]) => ({
    name: k.replace("level_", "Уровень "),
    value: v,
  }));

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>Статистика</Title>
        <Select
          value={days}
          onChange={setDays}
          options={[
            { value: 7, label: "7 дней" },
            { value: 30, label: "30 дней" },
            { value: 90, label: "90 дней" },
          ]}
          style={{ width: 120 }}
        />
      </Space>

      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={6}>
          <Card>
            <Statistic title="Обработано" value={stats.total_processed} valueStyle={{ color: "#52c41a" }} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="Пропущено" value={stats.total_skipped} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="Ошибок" value={stats.total_errors} valueStyle={{ color: "#f5222d" }} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="Автоответ %" value={stats.auto_response_rate} suffix="%" valueStyle={{ color: "#1677ff" }} />
          </Card>
        </Col>
      </Row>

      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={16}>
          <Card title="Объём по дням">
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={daily}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="date" fontSize={12} />
                <YAxis />
                <Tooltip />
                <Bar dataKey="processed" name="Обработано" fill="#52c41a" />
                <Bar dataKey="skipped" name="Пропущено" fill="#d9d9d9" />
                <Bar dataKey="errors" name="Ошибки" fill="#f5222d" />
              </BarChart>
            </ResponsiveContainer>
          </Card>
        </Col>
        <Col span={8}>
          <Card title="Эскалация">
            <ResponsiveContainer width="100%" height={300}>
              <PieChart>
                <Pie data={pieData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={100} label>
                  {pieData.map((_entry, index) => (
                    <Cell key={index} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Legend />
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </Card>
        </Col>
      </Row>

      <Card title="Топ шаблонов">
        <Table
          rowKey="code"
          dataSource={stats.top_templates}
          pagination={false}
          size="small"
          columns={[
            { title: "Код", dataIndex: "code", width: 200 },
            { title: "Название", dataIndex: "name" },
            { title: "Количество", dataIndex: "count", width: 120 },
          ]}
        />
      </Card>
    </div>
  );
}

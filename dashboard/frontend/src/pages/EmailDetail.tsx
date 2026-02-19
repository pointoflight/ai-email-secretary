import React, { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  Card,
  Descriptions,
  Tag,
  Typography,
  Spin,
  Button,
  Timeline,
  Collapse,
} from "antd";
import { ArrowLeftOutlined } from "@ant-design/icons";
import dayjs from "dayjs";
import { fetchEmail, type EmailDetail } from "../api";

const { Title, Paragraph, Text } = Typography;

export default function EmailDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [email, setEmail] = useState<EmailDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    fetchEmail(Number(id))
      .then(setEmail)
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <Spin size="large" style={{ display: "block", margin: "100px auto" }} />;
  if (!email) return <div>Письмо не найдено</div>;

  const extracted = email.extracted_data as Record<string, unknown> | null;
  const items = (extracted?.items as Record<string, unknown>[]) || [];

  return (
    <div>
      <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/emails")} style={{ marginBottom: 16 }}>
        Назад
      </Button>

      <Title level={3}>{email.subject || "(без темы)"}</Title>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        {/* Left column */}
        <div>
          <Card title="Информация о письме" size="small">
            <Descriptions column={1} size="small">
              <Descriptions.Item label="От">{email.from_name} &lt;{email.from_email}&gt;</Descriptions.Item>
              <Descriptions.Item label="Компания">{email.company || "—"}</Descriptions.Item>
              <Descriptions.Item label="Получено">{email.received_at ? dayjs(email.received_at).format("DD.MM.YYYY HH:mm") : "—"}</Descriptions.Item>
              <Descriptions.Item label="Обработано">{email.processed_at ? dayjs(email.processed_at).format("DD.MM.YYYY HH:mm") : "—"}</Descriptions.Item>
              <Descriptions.Item label="Статус">
                <Tag color={email.status === "processed" ? "green" : email.status === "error" ? "red" : "default"}>
                  {email.status}
                </Tag>
              </Descriptions.Item>
              {email.filter_reason && <Descriptions.Item label="Причина фильтра">{email.filter_reason}</Descriptions.Item>}
              {email.error_message && <Descriptions.Item label="Ошибка"><Text type="danger">{email.error_message}</Text></Descriptions.Item>}
              {email.bitrix_lead_id && <Descriptions.Item label="Bitrix24 лид">#{email.bitrix_lead_id}</Descriptions.Item>}
            </Descriptions>
          </Card>

          <Card title="Текст письма" size="small" style={{ marginTop: 16 }}>
            <pre style={{ whiteSpace: "pre-wrap", maxHeight: 400, overflow: "auto", fontSize: 13 }}>
              {email.raw_body || "(пусто)"}
            </pre>
          </Card>
        </div>

        {/* Right column */}
        <div>
          <Card title="Классификация" size="small">
            <Descriptions column={1} size="small">
              <Descriptions.Item label="Шаблон">
                {email.template_code ? `${email.template_code} (${email.template_name})` : "—"}
              </Descriptions.Item>
              <Descriptions.Item label="Уровень эскалации">
                {email.escalation_level != null ? (
                  <Tag color={email.escalation_level === 1 ? "blue" : email.escalation_level === 2 ? "orange" : "red"}>
                    Уровень {email.escalation_level}
                  </Tag>
                ) : "—"}
              </Descriptions.Item>
              <Descriptions.Item label="Уверенность AI">
                {email.confidence != null ? `${(email.confidence * 100).toFixed(0)}%` : "—"}
              </Descriptions.Item>
              <Descriptions.Item label="Ответ отправлен">{email.response_sent ? "Да" : "Нет"}</Descriptions.Item>
              <Descriptions.Item label="Менеджер уведомлён">{email.manager_notified ? "Да" : "Нет"}</Descriptions.Item>
            </Descriptions>
          </Card>

          {extracted && (
            <Card title="Извлечённые данные" size="small" style={{ marginTop: 16 }}>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="Отправитель">{String(extracted.sender_name || "—")}</Descriptions.Item>
                <Descriptions.Item label="Компания">{String(extracted.company_name || "—")}</Descriptions.Item>
                <Descriptions.Item label="Тип запроса">{String(extracted.request_type || "—")}</Descriptions.Item>
                <Descriptions.Item label="Язык">{String(extracted.language || "—")}</Descriptions.Item>
                <Descriptions.Item label="Резюме">{String(extracted.summary || "—")}</Descriptions.Item>
              </Descriptions>

              {items.length > 0 && (
                <Collapse
                  size="small"
                  items={[{
                    key: "1",
                    label: `Позиции (${items.length})`,
                    children: (
                      <div style={{ maxHeight: 300, overflow: "auto" }}>
                        {items.map((item, i) => (
                          <div key={i} style={{ borderBottom: "1px solid #f0f0f0", padding: "4px 0", fontSize: 13 }}>
                            <strong>{i + 1}.</strong>{" "}
                            {String(item.part_number || "")} {String(item.name || "")}{" "}
                            {item.manufacturer ? <Tag>{String(item.manufacturer)}</Tag> : null}
                            {item.quantity != null && <span> x{String(item.quantity)}</span>}
                          </div>
                        ))}
                      </div>
                    ),
                  }]}
                  style={{ marginTop: 12 }}
                />
              )}
            </Card>
          )}

          {email.processing_logs.length > 0 && (
            <Card title="Лог обработки" size="small" style={{ marginTop: 16 }}>
              <Timeline
                items={email.processing_logs.map((log) => ({
                  color: log.status === "ok" ? "green" : "red",
                  children: (
                    <div style={{ fontSize: 13 }}>
                      <strong>{log.step}</strong>
                      {log.duration_ms != null && <span style={{ color: "#888" }}> ({log.duration_ms}ms)</span>}
                      {log.detail && <div style={{ color: "#666" }}>{log.detail}</div>}
                      {log.error && <div style={{ color: "red" }}>{log.error}</div>}
                    </div>
                  ),
                }))}
              />
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

import React, { useEffect, useState } from "react";
import {
  Card,
  Form,
  Input,
  InputNumber,
  Switch,
  Button,
  Typography,
  message,
  Spin,
  Slider,
} from "antd";
import { fetchSettings, updateSettings, type AppSettings } from "../api";

const { Title } = Typography;

export default function Settings() {
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [emailEnabled, setEmailEnabled] = useState(true);

  useEffect(() => {
    fetchSettings()
      .then((s) => {
        form.setFieldsValue(s);
        setEmailEnabled(s.notify_manager_email);
      })
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async () => {
    const values = await form.validateFields();
    setSaving(true);
    try {
      await updateSettings(values);
      message.success("Настройки сохранены");
    } catch {
      message.error("Ошибка сохранения");
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <Spin size="large" style={{ display: "block", margin: "100px auto" }} />;

  return (
    <div style={{ maxWidth: 600 }}>
      <Title level={3}>Настройки</Title>
      <Card>
        <Form form={form} layout="vertical">
          <Form.Item
            name="notify_manager_email"
            label="Уведомления руководителю на email"
            valuePropName="checked"
            extra={
              emailEnabled
                ? "Эскалации уровня 2 и 3 отправляются на email и в Telegram."
                : "Эскалации отправляются только в Telegram-бот."
            }
          >
            <Switch
              checkedChildren="Вкл"
              unCheckedChildren="Выкл"
              onChange={(checked) => setEmailEnabled(checked)}
            />
          </Form.Item>

          {emailEnabled && (
            <Form.Item
              name="manager_email"
              label="Email руководителя"
              rules={[{ required: true, type: "email", message: "Введите корректный email" }]}
            >
              <Input placeholder="manager@example.com" />
            </Form.Item>
          )}

          <Form.Item
            name="poll_interval_seconds"
            label="Интервал проверки почты (секунды)"
          >
            <InputNumber min={30} max={600} style={{ width: "100%" }} />
          </Form.Item>

          <Form.Item
            name="confidence_threshold"
            label="Порог уверенности AI (ниже — эскалация повышается)"
          >
            <Slider min={0} max={1} step={0.05} marks={{ 0: "0", 0.5: "0.5", 0.7: "0.7", 1: "1" }} />
          </Form.Item>

          <Form.Item
            name="pilot_mode"
            label="Пилотный режим"
            valuePropName="checked"
            extra="В пилотном режиме автоответы отправляются руководителю на проверку, а не клиентам."
          >
            <Switch checkedChildren="Вкл" unCheckedChildren="Выкл" />
          </Form.Item>

          <Form.Item>
            <Button type="primary" onClick={handleSave} loading={saving}>
              Сохранить
            </Button>
          </Form.Item>
        </Form>
      </Card>
    </div>
  );
}

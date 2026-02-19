import React, { useEffect, useState } from "react";
import {
  Table,
  Tag,
  Modal,
  Form,
  Input,
  Select,
  Switch,
  Button,
  Typography,
  message,
} from "antd";
import { PlusOutlined } from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import { fetchTemplates, updateTemplate, createTemplate, type Template } from "../api";

const { Title } = Typography;
const { TextArea } = Input;

export default function Templates() {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState<Template | null>(null);
  const [creating, setCreating] = useState(false);
  const [form] = Form.useForm();
  const [createForm] = Form.useForm();

  const load = async () => {
    setLoading(true);
    try {
      setTemplates(await fetchTemplates());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSave = async () => {
    if (!editing) return;
    const values = await form.validateFields();
    await updateTemplate(editing.id, values);
    message.success("Шаблон сохранён");
    setEditing(null);
    load();
  };

  const handleCreate = async () => {
    try {
      const values = await createForm.validateFields();
      await createTemplate(values);
      message.success("Шаблон создан");
      setCreating(false);
      createForm.resetFields();
      load();
    } catch (err: any) {
      if (err?.message?.includes("409")) {
        message.error("Шаблон с таким кодом уже существует");
      } else if (err?.errorFields) {
        // validation error — form will show inline messages
      } else {
        message.error("Ошибка создания шаблона");
      }
    }
  };

  const columns: ColumnsType<Template> = [
    { title: "Код", dataIndex: "code", width: 180 },
    { title: "Название", dataIndex: "name", ellipsis: true },
    {
      title: "Уровень",
      dataIndex: "escalation_level",
      width: 100,
      render: (v) => (
        <Tag color={v === 1 ? "blue" : v === 2 ? "orange" : "red"}>
          Уровень {v}
        </Tag>
      ),
    },
    {
      title: "Активен",
      dataIndex: "is_active",
      width: 90,
      render: (v) => (v ? <Tag color="green">Да</Tag> : <Tag>Нет</Tag>),
    },
  ];

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>Шаблоны ответов ({templates.length})</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreating(true)}>
          Добавить шаблон
        </Button>
      </div>
      <Table
        rowKey="id"
        columns={columns}
        dataSource={templates}
        loading={loading}
        pagination={false}
        size="middle"
        onRow={(record) => ({
          onClick: () => {
            setEditing(record);
            form.setFieldsValue(record);
          },
          style: { cursor: "pointer" },
        })}
      />

      {/* Edit modal */}
      <Modal
        title={editing ? `Редактирование: ${editing.code}` : ""}
        open={!!editing}
        onOk={handleSave}
        onCancel={() => setEditing(null)}
        width={700}
        okText="Сохранить"
        cancelText="Отмена"
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="Название">
            <Input />
          </Form.Item>
          <Form.Item name="description" label="Описание">
            <TextArea rows={2} />
          </Form.Item>
          <Form.Item name="escalation_level" label="Уровень эскалации">
            <Select
              options={[
                { value: 1, label: "1 — Автоответ" },
                { value: 2, label: "2 — Ответ + уведомление" },
                { value: 3, label: "3 — Только менеджер" },
              ]}
            />
          </Form.Item>
          <Form.Item name="subject_template" label="Шаблон темы">
            <Input />
          </Form.Item>
          <Form.Item name="body_template" label="Тело письма">
            <TextArea rows={10} style={{ fontFamily: "monospace", fontSize: 13 }} />
          </Form.Item>
          <Form.Item name="is_active" label="Активен" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>

      {/* Create modal */}
      <Modal
        title="Новый шаблон"
        open={creating}
        onOk={handleCreate}
        onCancel={() => { setCreating(false); createForm.resetFields(); }}
        width={700}
        okText="Создать"
        cancelText="Отмена"
      >
        <Form
          form={createForm}
          layout="vertical"
          initialValues={{
            escalation_level: 1,
            is_active: true,
            subject_template: "Re: {original_subject}",
          }}
        >
          <Form.Item
            name="code"
            label="Код шаблона"
            rules={[{ required: true, message: "Введите уникальный код" }]}
            extra="Уникальный идентификатор, например: price_request_custom"
          >
            <Input placeholder="my_template_code" />
          </Form.Item>
          <Form.Item name="name" label="Название" rules={[{ required: true, message: "Введите название" }]}>
            <Input placeholder="Мой шаблон" />
          </Form.Item>
          <Form.Item name="description" label="Описание">
            <TextArea rows={2} placeholder="Краткое описание, когда использовать этот шаблон" />
          </Form.Item>
          <Form.Item name="escalation_level" label="Уровень эскалации">
            <Select
              options={[
                { value: 1, label: "1 — Автоответ" },
                { value: 2, label: "2 — Ответ + уведомление" },
                { value: 3, label: "3 — Только менеджер" },
              ]}
            />
          </Form.Item>
          <Form.Item name="subject_template" label="Шаблон темы">
            <Input />
          </Form.Item>
          <Form.Item
            name="body_template"
            label="Тело письма"
            rules={[{ required: true, message: "Введите тело шаблона" }]}
          >
            <TextArea
              rows={10}
              style={{ fontFamily: "monospace", fontSize: 13 }}
              placeholder={"Добрый день, {sender_name}!\n\nСпасибо за ваш запрос...\n\nС уважением,\nКоманда"}
            />
          </Form.Item>
          <Form.Item name="is_active" label="Активен" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

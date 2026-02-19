import React, { useState } from "react";
import { Routes, Route, useNavigate, useLocation } from "react-router-dom";
import { ConfigProvider, Layout, Menu, theme, Input, Button, Form, Card } from "antd";
import {
  MailOutlined,
  FileTextOutlined,
  BarChartOutlined,
  SettingOutlined,
} from "@ant-design/icons";

import EmailLog from "./pages/EmailLog";
import EmailDetailPage from "./pages/EmailDetail";
import Templates from "./pages/Templates";
import Stats from "./pages/Stats";
import Settings from "./pages/Settings";

const { Sider, Content, Header } = Layout;

function LoginForm({ onLogin }: { onLogin: (u: string, p: string) => void }) {
  return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", height: "100vh", background: "#f0f2f5" }}>
      <Card title="AI Secretary — Вход" style={{ width: 360 }}>
        <Form
          onFinish={(values) => onLogin(values.username, values.password)}
          initialValues={{ username: "", password: "" }}
        >
          <Form.Item name="username" rules={[{ required: true, message: "Введите логин" }]}>
            <Input placeholder="Логин" />
          </Form.Item>
          <Form.Item name="password" rules={[{ required: true, message: "Введите пароль" }]}>
            <Input.Password placeholder="Пароль" />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" block>Войти</Button>
          </Form.Item>
        </Form>
      </Card>
    </div>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(() => !!sessionStorage.getItem("auth_user"));
  const navigate = useNavigate();
  const location = useLocation();

  if (!authed) {
    return (
      <ConfigProvider theme={{ algorithm: theme.defaultAlgorithm }}>
        <LoginForm
          onLogin={(u, p) => {
            sessionStorage.setItem("auth_user", u);
            sessionStorage.setItem("auth_pass", p);
            setAuthed(true);
          }}
        />
      </ConfigProvider>
    );
  }

  const menuKey = location.pathname.split("/")[1] || "emails";

  return (
    <ConfigProvider theme={{ algorithm: theme.defaultAlgorithm }}>
      <Layout style={{ minHeight: "100vh" }}>
        <Sider breakpoint="lg" collapsedWidth={60} theme="light" style={{ borderRight: "1px solid #f0f0f0" }}>
          <div style={{ padding: "16px 12px", fontWeight: 700, fontSize: 15, textAlign: "center", borderBottom: "1px solid #f0f0f0" }}>
            AI Secretary
          </div>
          <Menu
            mode="inline"
            selectedKeys={[menuKey]}
            onClick={({ key }) => navigate(`/${key}`)}
            items={[
              { key: "emails", icon: <MailOutlined />, label: "Письма" },
              { key: "templates", icon: <FileTextOutlined />, label: "Шаблоны" },
              { key: "stats", icon: <BarChartOutlined />, label: "Статистика" },
              { key: "settings", icon: <SettingOutlined />, label: "Настройки" },
            ]}
          />
        </Sider>
        <Layout>
          <Content style={{ margin: 24 }}>
            <Routes>
              <Route path="/" element={<EmailLog />} />
              <Route path="/emails" element={<EmailLog />} />
              <Route path="/emails/:id" element={<EmailDetailPage />} />
              <Route path="/templates" element={<Templates />} />
              <Route path="/stats" element={<Stats />} />
              <Route path="/settings" element={<Settings />} />
            </Routes>
          </Content>
        </Layout>
      </Layout>
    </ConfigProvider>
  );
}

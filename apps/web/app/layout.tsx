import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Сократ — учебный кабинет",
  description: "Локальный интерфейс учебного проекта Сократ.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ru">
      <body>{children}</body>
    </html>
  );
}

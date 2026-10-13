import type { Metadata } from "next";
import { connection } from "next/server";
import "./globals.css";

export const metadata: Metadata = {
  title: "Сократ — учебный кабинет",
  description: "Локальный интерфейс учебного проекта Сократ.",
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  await connection();

  return (
    <html lang="ru">
      <body>{children}</body>
    </html>
  );
}

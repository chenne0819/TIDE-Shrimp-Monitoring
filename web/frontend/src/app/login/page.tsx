import type { Metadata } from "next";
import { LoginForm } from "@/components/login-form";
import { loginNext } from "@/lib/login-next";
import "./login.css";

export const metadata: Metadata = { title: "登入" };

export default async function LoginPage({ searchParams }: {
  searchParams: Promise<{ next?: string | string[] }>;
}) {
  const { next } = await searchParams;
  return <LoginForm next={loginNext(typeof next === "string" ? next : undefined)} />;
}

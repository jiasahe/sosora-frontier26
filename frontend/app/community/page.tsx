import type { Metadata, Viewport } from "next";
import { Community } from "@/components/frontier/Community";
import "../frontier.css";

export const metadata: Metadata = { title: "SOSora Community", description: "Report safety, needs and road conditions in a simulated preparedness exercise." };
export const viewport: Viewport = { themeColor: "#f5f7f6", width: "device-width", initialScale: 1 };
export default function Page() { return <Community />; }

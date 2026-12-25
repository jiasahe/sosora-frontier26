import type { Metadata } from "next";
import { AfterActionPage } from "@/components/frontier/AfterActionPage";
import "../frontier.css";

export const metadata: Metadata = { title: "SOSora After-action report", description: "What was decided, on what evidence, and what stayed unknown." };
export default function Page() { return <AfterActionPage />; }

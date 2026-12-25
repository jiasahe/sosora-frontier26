import type { Metadata } from "next";
import { EvaluationPage } from "@/components/frontier/EvaluationPage";
import "../frontier.css";

export const metadata: Metadata = { title: "SOSora Evaluation", description: "Three ways to spend the same number of checks, compared on synthetic scenarios." };
export default function Page() { return <EvaluationPage />; }

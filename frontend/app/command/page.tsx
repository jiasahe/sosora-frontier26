import type { Metadata } from "next";
import { CommandCenter } from "@/components/frontier/CommandCenter";
import "../frontier.css";

export const metadata: Metadata = { title: "SOSora Command", description: "Decide which unknown road to check next, in a simulated exercise." };
export default function Page() { return <CommandCenter />; }

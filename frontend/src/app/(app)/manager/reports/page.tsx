import { ReportsView } from "@/components/reports/ReportsView";

export const dynamic = "force-dynamic";

export default function ManagerReportsPage() {
    return <ReportsView scope="company" />;
}

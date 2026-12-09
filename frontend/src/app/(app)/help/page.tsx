import { AssistantChat } from "@/components/help/assistant-chat";
import { ASSISTANT_NAME } from "@/lib/assistant-name";

export default function HelpPage() {
    return (
        <div className="mx-auto flex min-h-0 w-full max-w-3xl flex-1 flex-col gap-4 md:gap-6">
            <h1 className="shrink-0 font-semibold text-lg md:text-2xl">{ASSISTANT_NAME}</h1>
            <AssistantChat />
        </div>
    );
}

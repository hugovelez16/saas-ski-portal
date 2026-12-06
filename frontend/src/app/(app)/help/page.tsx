import { AssistantChat } from "@/components/help/assistant-chat";
import { ASSISTANT_NAME } from "@/lib/assistant-name";

export default function HelpPage() {
    return (
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
            <h1 className="font-semibold text-lg md:text-2xl">{ASSISTANT_NAME}</h1>
            <AssistantChat />
        </div>
    );
}

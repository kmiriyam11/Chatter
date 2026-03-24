import { Image, Spinner, ToolbarButton, tokens } from "@fluentui/react-components";
import { bundleIcon, EditFilled, EditRegular } from "@fluentui/react-icons";
import { UserMessageV2 as CopilotUserMessage } from "@fluentui-copilot/react-copilot-chat";
import { Suspense } from "react";

import { useFormatTimestamp } from "./hooks/useFormatTimestamp";
import { IUserMessageProps } from "./chatbot/types";

import { Markdown } from "../core/Markdown";

import styles from "./AgentPreviewChatBot.module.css";

const EditIcon = bundleIcon(EditFilled, EditRegular);

export function UserMessage({
  message,
  onEditMessage,
}: IUserMessageProps): JSX.Element {
  const formatTimestamp = useFormatTimestamp();

  return (
    <CopilotUserMessage
      key={message.id}
      actionBar={
        <ToolbarButton
          appearance="transparent"
          aria-label="Edit"
          icon={<EditIcon aria-hidden={true} />}
          onClick={() => {
            onEditMessage(message.id);
          }}
        />
      }
      className={styles.userMessage}
      timestamp={
        message.more?.time ? formatTimestamp(new Date(message.more.time)) : ""
      }
    >
      {message.images && message.images.length > 0 && (
        <div
          style={{
            display: "flex",
            gap: "8px",
            marginBottom: "8px",
            flexWrap: "wrap",
          }}
        >
          {message.images.map((img) => (
            <div
              key={img.id}
              style={{
                borderRadius: "8px",
                overflow: "hidden",
                border: `1px solid ${tokens.colorNeutralStroke2}`,
                maxWidth: "200px",
              }}
            >
              <Image
                src={img.dataUrl}
                alt={img.filename}
                style={{
                  width: "100%",
                  height: "auto",
                  maxHeight: "200px",
                  objectFit: "contain",
                  display: "block",
                }}
              />
            </div>
          ))}
        </div>
      )}
      <Suspense fallback={<Spinner size="small" />}>
        <Markdown content={message.content} />
      </Suspense>
    </CopilotUserMessage>
  );
}

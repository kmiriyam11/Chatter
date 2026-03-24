import React, { useState, useEffect, useRef } from "react";
import {
  ChatInput as ChatInputFluent,
  ImperativeControlPlugin,
  ImperativeControlPluginRef,
} from "@fluentui-copilot/react-copilot";
import { Button, Image, tokens } from "@fluentui/react-components";
import { ImageRegular, DismissCircleRegular } from "@fluentui/react-icons";
import { ChatInputProps, IImageAttachment } from "./types";

export const ChatInput: React.FC<ChatInputProps> = ({
  onSubmit,
  isGenerating,
  currentUserMessage,
}) => {
  const [inputText, setInputText] = useState<string>("");
  const [attachedImages, setAttachedImages] = useState<IImageAttachment[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const controlRef = useRef<ImperativeControlPluginRef>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (currentUserMessage !== undefined) {
      controlRef.current?.setInputText(currentUserMessage ?? "");
    }
  }, [currentUserMessage]);

  const onMessageSend = (text: string): void => {
    if ((text && text.trim() !== "") || attachedImages.length > 0) {
      onSubmit(text.trim(), attachedImages.length > 0 ? attachedImages : undefined);
      setInputText("");
      setAttachedImages([]);
      controlRef.current?.setInputText("");
    }
  };

  const handleImageUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    setIsUploading(true);
    try {
      for (const file of Array.from(files)) {
        if (!file.type.startsWith("image/")) continue;

        const formData = new FormData();
        formData.append("file", file);

        const response = await fetch("/upload-image", {
          method: "POST",
          body: formData,
          credentials: "include",
        });

        if (response.ok) {
          const data = await response.json();
          setAttachedImages((prev) => [
            ...prev,
            {
              id: data.id,
              dataUrl: data.data_url,
              filename: data.filename,
              contentType: data.content_type,
              size: data.size,
            },
          ]);
        } else {
          console.error("Failed to upload image:", await response.text());
        }
      }
    } catch (error) {
      console.error("Error uploading image:", error);
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const removeImage = (id: string) => {
    setAttachedImages((prev) => prev.filter((img) => img.id !== id));
  };

  return (
    <div style={{ width: "100%" }}>
      {attachedImages.length > 0 && (
        <div
          style={{
            display: "flex",
            gap: "8px",
            padding: "8px 12px",
            flexWrap: "wrap",
            borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
          }}
        >
          {attachedImages.map((img) => (
            <div
              key={img.id}
              style={{
                position: "relative",
                width: "64px",
                height: "64px",
                borderRadius: "6px",
                overflow: "hidden",
                border: `1px solid ${tokens.colorNeutralStroke1}`,
              }}
            >
              <Image
                src={img.dataUrl}
                alt={img.filename}
                style={{ width: "100%", height: "100%", objectFit: "cover" }}
              />
              <Button
                appearance="subtle"
                icon={<DismissCircleRegular />}
                size="small"
                style={{
                  position: "absolute",
                  top: "-4px",
                  right: "-4px",
                  minWidth: "auto",
                  padding: "0",
                  background: tokens.colorNeutralBackground1,
                  borderRadius: "50%",
                }}
                onClick={() => removeImage(img.id)}
              />
            </div>
          ))}
        </div>
      )}
      <div style={{ display: "flex", alignItems: "flex-end", gap: "4px", width: "100%" }}>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/png,image/jpeg,image/gif,image/webp"
          multiple
          style={{ display: "none" }}
          onChange={handleImageUpload}
        />
        <Button
          appearance="subtle"
          icon={<ImageRegular />}
          disabled={isGenerating || isUploading}
          onClick={() => fileInputRef.current?.click()}
          aria-label="Upload radiology image"
          title="Upload radiology image"
          style={{ minWidth: "auto", flexShrink: 0 }}
        />
        <div style={{ flex: 1 }}>
          <ChatInputFluent
            aria-label="Chat Input"
            charactersRemainingMessage={(_value: number) => ``}
            data-testid="chat-input"
            disableSend={isGenerating || isUploading}
            history={true}
            isSending={isGenerating}
            onChange={(
              _: React.ChangeEvent<HTMLInputElement>,
              d: { value: string }
            ) => {
              setInputText(d.value);
            }}
            onSubmit={() => {
              onMessageSend(inputText ?? "");
            }}
            placeholderValue={
              attachedImages.length > 0
                ? "Describe what you'd like analyzed, or just send the image..."
                : "Upload a radiology image or type your message..."
            }
          >
            <ImperativeControlPlugin ref={controlRef} />
          </ChatInputFluent>
        </div>
      </div>
    </div>
  );
};

export default ChatInput;

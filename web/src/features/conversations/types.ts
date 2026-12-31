export type Chat = {
  clientId: string;
  conversationId?: string;
  name: string;
  title: string;
  ask: string;
  analysis?: string;
  answer: string;
  nextQuestions?: string[];
  type: number;
  archived?: boolean;
  pinned?: boolean;
  group?: string;
  removed?: boolean;
  renamed?: boolean;
};

export type ChatPage = "归档" | "文件夹";

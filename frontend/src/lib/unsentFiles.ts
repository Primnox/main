/* Attachment chips not sent yet, by chat. Held outside the chat view so that
 * opening another chat, or Settings, doesn't throw away what was attached. */
const byChat = new Map<string, unknown[]>();

export const unsentFiles = {
  get<T>(chatId: string): T[] | undefined {
    return byChat.get(chatId) as T[] | undefined;
  },
  keep(chatId: string, files: unknown[]): void {
    if (files.length) byChat.set(chatId, files);
    else byChat.delete(chatId);
  },
  clear(): void {
    byChat.clear();
  },
};

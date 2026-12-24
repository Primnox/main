/* A chat dragged from the sidebar onto a project goes into it, as it does onto the project's row there (RecentsPanel). */
import { useState, type DragEvent } from 'react';
import { CHAT_DRAG } from '../RecentsPanel';

export function useChatDrop(drop: (projectId: string, chatId: string) => void) {
  const [over, setOver] = useState<string | null>(null);
  const on = (id: string) => ({
    'data-over': over === id || undefined,
    onDragOver: (e: DragEvent) => {
      if (!e.dataTransfer.types.includes(CHAT_DRAG)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = 'move';
      if (over !== id) setOver(id);
    },
    onDragLeave: (e: DragEvent) => {
      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(null);
    },
    onDrop: (e: DragEvent) => {
      setOver(null);
      const chat = e.dataTransfer.getData(CHAT_DRAG);
      if (!chat) return;
      e.preventDefault();
      drop(id, chat);
    },
  });
  return on;
}

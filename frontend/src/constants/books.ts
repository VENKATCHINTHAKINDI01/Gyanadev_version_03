import { ComponentType } from "react";
import { SwordsIcon, BowIcon, LotusIcon } from "../components/Icons";
import { Book } from "../utils/api";

export interface BookInfo {
  id: Book;
  label: string;
  color: string;
  Icon: ComponentType<{ size?: number; color?: string }>;
}

/** Shared book metadata so Dashboard, Quiz, and any future page stay visually
 * consistent instead of each re-declaring their own color/icon literals. */
export const BOOKS: BookInfo[] = [
  { id: "mahabharata", label: "Mahabharata", color: "#F2600A", Icon: SwordsIcon },
  { id: "ramayana", label: "Ramayana", color: "#0B8683", Icon: BowIcon },
  { id: "bhagavad_gita", label: "Bhagavad Gita", color: "#B37D00", Icon: LotusIcon },
];

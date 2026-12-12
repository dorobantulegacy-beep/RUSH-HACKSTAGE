export interface FeedPost {
  id: string;
  festival_id: string;
  festival_name: string;
  festival_color: string;
  artist_name: string;
  stage_name: string;
  format: "reel" | "carousel";
  image_url: string;
  media_url?: string;
  headline: string;
  caption: string;
  hashtags: string[];
  posted_ago: string;
  turnaround_label: string;
  turnaround_sec: number;
  likes: number;
  liked_by_me?: boolean;
  comments: {
    id: string;
    author: string;
    festival_tag: string;
    text: string;
    time: string;
  }[];
}

export interface ChatMessage {
  id: string;
  author: string;
  role_or_festival: string;
  accent_color: string;
  text: string;
  time: string;
  attachment_label?: string;
  is_me?: boolean;
}

export interface ChatChannel {
  id: string;
  name: string;
  topic: string;
  scope: "festival" | "inter";
  festival_id?: string;
  unread?: number;
  messages: ChatMessage[];
}

export const INITIAL_FEED_POSTS: FeedPost[] = [];

export const INITIAL_CHAT_CHANNELS: ChatChannel[] = [
  {
    id: "ch-bp-general",
    name: "general",
    topic: "Live coordination across stages and social desk",
    scope: "festival",
    festival_id: "beach-please",
    messages: [],
  },
  {
    id: "inter-lounge",
    name: "all-festivals",
    topic: "Open hub for cross-festival media teams",
    scope: "inter",
    messages: [],
  },
];

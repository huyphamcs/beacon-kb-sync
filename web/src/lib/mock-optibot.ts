import type { AgentActivityItem } from "@/components/agents/agent-activity";
import type { CitationItem } from "@/components/agents/citations";

export interface HealthInfo {
  status: string;
  mode: "openai" | "local-kb" | "mock";
  articles_count: number;
  vector_store_id: string | null;
  assistant_id: string | null;
  last_run: {
    timestamp_utc?: string;
    added: number;
    updated: number;
    skipped: number;
    files_embedded: number;
    chunks_embedded: number;
  } | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: CitationItem[];
  activity?: AgentActivityItem[];
  durationSec?: number;
  streaming?: boolean;
  timestamp: string;
}

export interface Conversation {
  id: string;
  title: string;
  threadId: string | null;
  messages: ChatMessage[];
}

export const STARTER_PROMPTS = [
  "How do I add a YouTube video?",
  "How do I restore deleted content from Trash?",
  "How do Split Screens & Screen Zones work?",
  "How does offline caching work?",
];

export const MOCK_HEALTH: HealthInfo = {
  status: "ok",
  mode: "mock",
  articles_count: 399,
  vector_store_id: "vs_optibot_demo_399",
  assistant_id: "asst_optibot_demo",
  last_run: {
    timestamp_utc: "2026-12-17T06:00:00Z",
    added: 3,
    updated: 2,
    skipped: 394,
    files_embedded: 5,
    chunks_embedded: 24,
  },
};

export const INITIAL_MOCK_CONVERSATIONS: Conversation[] = [
  {
    id: "conv-youtube",
    title: "Adding a YouTube video",
    threadId: "mock-thread-youtube",
    messages: [
      {
        id: "m-1",
        role: "user",
        content: "How do I add a YouTube video?",
        timestamp: "10:20 AM",
      },
      {
        id: "m-2",
        role: "assistant",
        content: [
          "• Open **Files/Assets** in the OptiSigns portal and click **Apps**.",
          "• Select **YouTube** from the app library.",
          "• Paste your YouTube video or playlist URL and give the asset a name.",
          "• Configure optional playback settings (auto-play, loop, or captions) and click **Save**.",
          "• Assign the YouTube asset directly to a screen or add it to a playlist.",
        ].join("\n"),
        citations: [
          {
            id: "yt-1",
            title: "How to Use the YouTube App",
            domain: "support.optisigns.com",
            url: "https://support.optisigns.com/hc/en-us/articles/360016375173-How-to-Use-the-YouTube-App",
          },
          {
            id: "yt-2",
            title: "How to Create and Use Playlists",
            domain: "support.optisigns.com",
            url: "https://support.optisigns.com/hc/en-us/articles/360016278054-How-to-Create-and-Use-Playlists",
          },
        ],
        activity: [
          {
            id: "act-1",
            type: "search",
            query: "YouTube video app OptiSigns",
            results: [
              {
                id: "res-1",
                title: "How to Use the YouTube App",
                domain: "support.optisigns.com",
                url: "https://support.optisigns.com/hc/en-us/articles/360016375173-How-to-Use-the-YouTube-App",
              },
            ],
          },
          {
            id: "act-2",
            type: "step",
            label: "Grounded answer in 2 OptiSigns Help Center articles",
            status: "complete",
          },
        ],
        durationSec: 1,
        timestamp: "10:20 AM",
      },
    ],
  },
];

interface MockEntry {
  keywords: string[];
  reply: string;
  citations: CitationItem[];
  searchQuery: string;
}

const MOCK_ENTRIES: MockEntry[] = [
  {
    keywords: ["youtube", "video", "embed", "stream"],
    searchQuery: "YouTube video app OptiSigns",
    reply: [
      "• Go to **Files/Assets → Apps** in your OptiSigns dashboard and choose **YouTube**.",
      "• Enter a **Name** and paste the YouTube video, live stream, or playlist URL.",
      "• Adjust playback options such as **Auto-play**, **Loop**, or **Closed Captions** if needed.",
      "• Click **Save** to store the asset in your library.",
      "• Push the asset to a screen or drop it into a Playlist or Split Screen zone.",
    ].join("\n"),
    citations: [
      {
        id: "c-yt-1",
        title: "How to Use the YouTube App",
        domain: "support.optisigns.com",
        url: "https://support.optisigns.com/hc/en-us/articles/360016375173-How-to-Use-the-YouTube-App",
      },
      {
        id: "c-yt-2",
        title: "How to Create and Use Playlists",
        domain: "support.optisigns.com",
        url: "https://support.optisigns.com/hc/en-us/articles/360016278054-How-to-Create-and-Use-Playlists",
      },
    ],
  },
  {
    keywords: ["trash", "restore", "deleted", "recover"],
    searchQuery: "Trash restore deleted content",
    reply: [
      "• Deleted files, playlists, and schedules are moved to **Trash** rather than removed immediately.",
      "• Open **Files/Assets** (or the relevant section) and click the **Trash** tab in the navigation.",
      "• Locate the item, open its **⋮** menu, and select **Restore** to return it to its original folder.",
      "• Choose **Delete Forever** only if you want to permanently purge the item.",
    ].join("\n"),
    citations: [
      {
        id: "c-trash-1",
        title: "How to Use Trash to Restore Deleted Content",
        domain: "support.optisigns.com",
        url: "https://support.optisigns.com/hc/en-us/articles/58353855836307-How-to-Use-Trash-to-Restore-Deleted-Content",
      },
    ],
  },
  {
    keywords: ["split", "zone", "zones", "layout"],
    searchQuery: "Split Screens Screen Zones layout",
    reply: [
      "• Open **Files/Assets → Apps** and select **Split Screen** to combine multiple zones on one display.",
      "• Pick a built-in template or create a **Custom Layout** with custom zone dimensions.",
      "• Assign separate **Assets** or **Playlists** to each zone (e.g., main video + side weather/ticker).",
      "• Save the Split Screen asset and assign it to your target screens.",
    ].join("\n"),
    citations: [
      {
        id: "c-split-1",
        title: "How to Use Split Screen App",
        domain: "support.optisigns.com",
        url: "https://support.optisigns.com/hc/en-us/articles/360026397113-How-to-Use-Split-Screen-App",
      },
    ],
  },
  {
    keywords: ["cache", "caching", "offline", "internet", "network"],
    searchQuery: "How offline caching works OptiSigns",
    reply: [
      "• OptiSigns players automatically download and **cache** assigned images, videos, and playlists locally.",
      "• If your Wi-Fi or internet drops, screens continue playing cached media without interruption.",
      "• Live web feeds (such as live YouTube streams or real-time dashboards) require an active connection to refresh.",
      "• Ensure your device has sufficient free storage so large video playlists can cache completely.",
    ].join("\n"),
    citations: [
      {
        id: "c-cache-1",
        title: "How Offline Caching Works on OptiSigns Players",
        domain: "support.optisigns.com",
        url: "https://support.optisigns.com/hc/en-us/articles/360021453654-Offline-Playback-and-Caching",
      },
    ],
  },
  {
    keywords: ["weather", "zoom", "25live", "app", "screen"],
    searchQuery: "OptiSigns Apps setup guide",
    reply: [
      "• Navigate to **Files/Assets → Apps** and search for the integration you want (e.g. **Weather**, **Zoom**, or **25Live**).",
      "• Configure the app's required source URL, location, or account credentials and click **Save**.",
      "• Preview the asset in the portal, then assign it directly to a screen or schedule it in a playlist.",
    ].join("\n"),
    citations: [
      {
        id: "c-app-1",
        title: "OptiSigns Meeting Viewer for Zoom",
        domain: "support.optisigns.com",
        url: "https://support.optisigns.com/hc/en-us/articles/57946980891027-OptiSigns-Meeting-Viewer-for-Zoom",
      },
      {
        id: "c-app-2",
        title: "How to Use the 25Live App",
        domain: "support.optisigns.com",
        url: "https://support.optisigns.com/hc/en-us/articles/58092679349907-How-to-Use-the-25Live-App",
      },
    ],
  },
];

export function getMockOptiBotReply(prompt: string): {
  reply: string;
  citations: CitationItem[];
  activity: AgentActivityItem[];
  durationSec: number;
} {
  const lower = prompt.toLowerCase();
  const matched =
    MOCK_ENTRIES.find((entry) =>
      entry.keywords.some((kw) => lower.includes(kw)),
    ) ?? null;

  if (matched) {
    return {
      reply: matched.reply,
      citations: matched.citations,
      activity: [
        {
          id: `search-${Date.now()}`,
          type: "search",
          query: matched.searchQuery,
          results: matched.citations.map((c) => ({
            id: c.id,
            title: c.title,
            domain: c.domain,
            url: c.url,
          })),
        },
        {
          id: `step-${Date.now()}`,
          type: "step",
          label: `Verified ${matched.citations.length} OptiSigns doc citation(s)`,
          status: "complete",
        },
      ],
      durationSec: 1,
    };
  }

  return {
    reply: [
      "• Here is what I found in the OptiSigns Help Center for your question:",
      "• Check **Files/Assets → Apps** to configure media, playlists, or split-screen layouts.",
      "• Use the **Screens** tab to pair devices, monitor online status, and push updates.",
      "• For account-specific troubleshooting, reach our Houston team at **support@optisigns.com**.",
    ].join("\n"),
    citations: [
      {
        id: "c-get-started",
        title: "Getting Started Guide",
        domain: "support.optisigns.com",
        url: "https://support.optisigns.com/hc/en-us/categories/360000902614-Getting-Started",
      },
    ],
    activity: [
      {
        id: `search-${Date.now()}`,
        type: "search",
        query: prompt,
        results: [
          {
            id: "c-get-started",
            title: "Getting Started Guide",
            domain: "support.optisigns.com",
            url: "https://support.optisigns.com/hc/en-us/categories/360000902614-Getting-Started",
          },
        ],
      },
      {
        id: `step-${Date.now()}`,
        type: "step",
        label: "Matched OptiSigns Getting Started documentation",
        status: "complete",
      },
    ],
    durationSec: 1,
  };
}

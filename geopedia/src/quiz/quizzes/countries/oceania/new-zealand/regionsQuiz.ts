/**
 * Quiz configuration for New Zealand's regions
 * and Chatham Islands Territory.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NEW_ZEALAND_REGION_QUESTIONS } from "./data/admin";

export const newZealandRegionsQuiz: FeatureQuiz = {
  id: "new-zealand-regions",
  name: "Regions",
  description:
    "Learn the 16 regions of New Zealand and Chatham Islands Territory.",

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "new-zealand-regions",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "island",
        label: "Island",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NEW_ZEALAND_REGION_QUESTIONS,
};

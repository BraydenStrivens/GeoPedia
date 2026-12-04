/**
 * Administrative quiz for France's regions.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FRANCE_REGION_QUESTIONS } from "./data/admin";

const description = `Learn the ${FRANCE_REGION_QUESTIONS.length} regions of metropolitan France.`;

export const franceRegionsQuiz: FeatureQuiz = {
  id: "france-regions",
  name: "Régions (Regions)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "france-regions",

  answerProperty: "admin_id",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: FRANCE_REGION_QUESTIONS,
};

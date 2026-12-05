/**
 * Administrative quiz for Belgium's regions.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { BELGIUM_REGION_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${BELGIUM_REGION_QUESTIONS.length} administrative regions of Belgium. ` +
  `Names are displayed in Dutch in Flanders and French in Wallonia. ` +
  `In Brussels, differing Dutch and French names are separated by a "/" (Dutch first, French second).`;

export const belgiumRegionsQuiz: FeatureQuiz = {
  id: "belgium-regions",
  name: "Regions",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "belgium-regions",

  answerProperty: "admin_id",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: BELGIUM_REGION_QUESTIONS,
};

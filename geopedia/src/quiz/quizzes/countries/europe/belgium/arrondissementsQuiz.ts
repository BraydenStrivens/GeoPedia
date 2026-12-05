/**
 * Administrative quiz for Belgium's administrative arrondissements.
 *
 * Supports grouping by region and province.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { BELGIUM_ARRONDISSEMENT_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${BELGIUM_ARRONDISSEMENT_QUESTIONS.length} administrative arrondissements of Belgium. ` +
  `Names are displayed in Dutch in Flanders and French in Wallonia. ` +
  `In Brussels, differing Dutch and French names are separated by a "/" (Dutch first, French second).`;

export const belgiumArrondissementsQuiz: FeatureQuiz = {
  id: "belgium-arrondissements",
  name: "Arrondissements (Districts)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "belgium-arrondissements",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
      {
        property: "province",
        label: "Province",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: BELGIUM_ARRONDISSEMENT_QUESTIONS,
};

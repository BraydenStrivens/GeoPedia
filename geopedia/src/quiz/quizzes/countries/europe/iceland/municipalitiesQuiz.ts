/**
 * Feature quiz for Iceland's municipalities.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { ICELAND_MUNICIPALITY_QUESTIONS } from "./data/admin";

const description = `Learn Iceland's ${ICELAND_MUNICIPALITY_QUESTIONS.length} municipalities (sveitarfélög).`;

export const icelandMunicipalitiesQuiz: FeatureQuiz = {
  id: "iceland-municipalities",
  name: "Sveitarfélög (Municipalities)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "iceland-municipalities",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: ICELAND_MUNICIPALITY_QUESTIONS,
};

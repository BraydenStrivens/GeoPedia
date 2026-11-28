/**
 * Feature quiz for Australia's local government areas.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { AUSTRALIA_LGA_QUESTIONS } from "./data/admin";

const description =
  `Learn the locations of ${AUSTRALIA_LGA_QUESTIONS.length} local government ` +
  `areas and named unincorporated areas across Australia. ` +
  `Local government area names can often be found on council signs, ` +
  `public infrastructure, and administrative signage.`;

export const australiaLocalGovernmentAreasQuiz: FeatureQuiz = {
  id: "australia-local-government-areas",
  name: "Local Government Areas",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "australia-local-government-areas",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "state",
        label: "State or Territory",
        valueType: "string",
      },
    ],
  },

  questions: AUSTRALIA_LGA_QUESTIONS,
};

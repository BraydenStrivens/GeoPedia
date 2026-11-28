/**
 * Quiz configuration for New Zealand's territorial authorities
 * and Auckland local board areas.
 *
 * Auckland is represented by its 21 local boards rather than
 * a single territorial authority feature.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NEW_ZEALAND_TERRITORIAL_AUTHORITY_QUESTIONS } from "./data/admin";

const description =
  `Learn New Zealand's territorial authorities and Auckland's ` +
  `local board areas. This quiz includes 53 districts, 12 cities, ` +
  `21 local boards, and Chatham Islands Territory. `;

export const newZealandTerritorialAuthoritiesQuiz: FeatureQuiz = {
  id: "new-zealand-territorial-authorities",
  name: "Territorial Authorities and Local Boards",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "new-zealand-territorial-authorities",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "island",
        label: "Island",
        valueType: "string",
      },
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
      {
        property: "type",
        label: "Type",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NEW_ZEALAND_TERRITORIAL_AUTHORITY_QUESTIONS,
};

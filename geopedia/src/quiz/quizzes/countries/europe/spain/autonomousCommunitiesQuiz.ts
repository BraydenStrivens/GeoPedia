/**
 * Administrative quiz for Spain's autonomous communities and cities.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_AUTONOMOUS_COMMUNITY_QUESTIONS } from "./data/admin";

const description = `Learn the ${SPAIN_AUTONOMOUS_COMMUNITY_QUESTIONS.length} autonomous communities and cities of Spain.`;

export const spainAutonomousCommunitiesQuiz: FeatureQuiz = {
  id: "spain-autonomous-communities",
  name: "Comunidades y Ciudades Autónomas (Autonomous Communities and Cities)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "spain-autonomous-communities",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "type",
        label: "Division Type",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: SPAIN_AUTONOMOUS_COMMUNITY_QUESTIONS,
};

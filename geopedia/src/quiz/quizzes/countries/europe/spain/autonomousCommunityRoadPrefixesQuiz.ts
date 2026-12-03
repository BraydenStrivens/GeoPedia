/**
 * Quiz for Spain's autonomous community road prefixes.
 *
 * Supports multiple road prefixes per autonomous community
 * and prefixes shared by multiple communities.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_AUTONOMOUS_COMMUNITY_ROAD_PREFIX_QUESTIONS } from "./data/roadPrefixes";

const description =
  `Learn the ${SPAIN_AUTONOMOUS_COMMUNITY_ROAD_PREFIX_QUESTIONS.length} road prefixes associated with Spain's autonomous communities. ` +
  `Some prefixes are shared by multiple autonomous communities.`;

export const spainAutonomousCommunityRoadPrefixesQuiz: FeatureQuiz = {
  id: "spain-autonomous-community-road-prefixes",
  name: "Autonomous Community Road Prefixes",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "spain-autonomous-community-road-prefixes",

  answerProperty: "road_prefixes",
  answerType: "multiple",

  questions: SPAIN_AUTONOMOUS_COMMUNITY_ROAD_PREFIX_QUESTIONS,
};

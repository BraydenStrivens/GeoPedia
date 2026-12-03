/**
 * Flag recognition quiz for Spain's autonomous communities
 * and autonomous cities.
 *
 * Reuses the autonomous communities administrative map and
 * associates each division with its corresponding flag image.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_AUTONOMOUS_COMMUNITY_FLAG_QUESTIONS } from "./data/flags";

const description = `Learn the flags of Spain's ${SPAIN_AUTONOMOUS_COMMUNITY_FLAG_QUESTIONS.length} autonomous communities and cities.`;

export const spainAutonomousCommunityFlagsQuiz: FeatureQuiz = {
  id: "spain-autonomous-community-flags",
  name: "Autonomous Community and City Flags",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "spain-autonomous-communities",

  answerProperty: "admin_id",
  answerType: "single",

  questions: SPAIN_AUTONOMOUS_COMMUNITY_FLAG_QUESTIONS,
};

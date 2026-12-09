/**
 * Geographic road numbering zone quiz for Great Britain.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UNITED_KINGDOM_ROAD_NUMBERING_ZONE_QUESTIONS } from "./data/roads";

const description =
  `Learn the ${UNITED_KINGDOM_ROAD_NUMBERING_ZONE_QUESTIONS.length} geographic road numbering zones of Great Britain. ` +
  `The first digit of an A or B road number generally indicates its geographic numbering zone. ` +
  `The boundaries in this quiz are approximated using the modern distribution of numbered roads in OpenStreetMap. ` +
  `Northern Ireland uses a separate road numbering system and is not included.`;

export const unitedKingdomRoadNumberingZonesQuiz: FeatureQuiz = {
  id: "united-kingdom-road-numbering-zones",
  name: "Road Numbering Zones",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "united-kingdom-road-numbering-zones",

  answerProperty: "zone",
  answerType: "single",

  questions: UNITED_KINGDOM_ROAD_NUMBERING_ZONE_QUESTIONS,
};

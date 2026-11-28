/**
 * Image-based utility pole quiz question data for Australia.
 *
 * Contains two questions for each of the six represented states
 * and territories, for a total of 12 questions.
 *
 * Each question has a unique answer ID corresponding to an entry
 * in the utility_pole_ids property of its map feature.
 */

import type { FeatureQuiz } from "@/types/quiz";

const IMAGE_DIRECTORY = "/data/countries/australia/utility-poles";

export const AUSTRALIA_UTILITY_POLE_QUESTIONS: FeatureQuiz["questions"] =
  [
    {
      answer: "nt_1",
      display: "Northern Territory",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/nt_1.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "nt_2",
      display: "Northern Territory",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/nt_2.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "qld_1",
      display: "Queensland",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/qld_1.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "qld_2",
      display: "Queensland",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/qld_2.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "sa_1",
      display: "South Australia",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/sa_1.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "sa_2",
      display: "South Australia",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/sa_2.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "tas_1",
      display: "Tasmania",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/tas_1.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "tas_2",
      display: "Tasmania",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/tas_2.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "vic_1",
      display: "Victoria",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/vic_1.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "vic_2",
      display: "Victoria",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/vic_2.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "wa_1",
      display: "Western Australia",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/wa_1.png`,
        alt: "Australian utility pole",
      },
    },
    {
      answer: "wa_2",
      display: "Western Australia",
      prompt: {
        type: "image",
        imageUrl: `${IMAGE_DIRECTORY}/wa_2.png`,
        alt: "Australian utility pole",
      },
    },
  ];

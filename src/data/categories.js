import {
  AIEmblem,
  BusinessEmblem,
  EducationEmblem,
  IndianNewsEmblem,
  PoliticsEmblem,
  ScienceEmblem,
  SportsEmblem,
  TechEmblem,
  WorldNewsEmblem,
} from '../components/CategoryEmblems';

export const NEWS_CATEGORIES = [
  {
    id: 'technology',
    title: 'Technology',
    description:
      'Software engineering, consumer devices, cloud infrastructure, cybersecurity, and digital platforms.',
    topics: ['Cloud', 'Cybersecurity', 'Software'],
    icon: TechEmblem,
  },
  {
    id: 'artificial-intelligence',
    title: 'Artificial Intelligence',
    description:
      'Machine learning research, foundation models, applied AI tools, and industry governance.',
    topics: ['ML Research', 'Models', 'Policy'],
    icon: AIEmblem,
  },
  {
    id: 'science',
    title: 'Science',
    description:
      'Peer-reviewed discoveries, space exploration, climate research, biology, and physics breakthroughs.',
    topics: ['Space', 'Climate', 'Discovery'],
    icon: ScienceEmblem,
  },
  {
    id: 'business',
    title: 'Business',
    description:
      'Markets, corporate strategy, startups, macroeconomic trends, and financial policy.',
    topics: ['Markets', 'Startups', 'Economy'],
    icon: BusinessEmblem,
  },
  {
    id: 'sports',
    title: 'Sports',
    description:
      'Major tournaments, match analysis, league standings, and athlete profiles across global sports.',
    topics: ['Cricket', 'Football', 'Tournaments'],
    icon: SportsEmblem,
  },
  {
    id: 'politics',
    title: 'Politics',
    description:
      'Public policy, legislative debates, elections, governance, and civic institutions.',
    topics: ['Policy', 'Parliament', 'Elections'],
    icon: PoliticsEmblem,
  },
  {
    id: 'education',
    title: 'Education',
    description:
      'Higher education, curriculum innovation, edtech, academic policy, and lifelong learning.',
    topics: ['Universities', 'EdTech', 'Curriculum'],
    icon: EducationEmblem,
  },
  {
    id: 'indian-news',
    title: 'Indian News',
    description:
      'National affairs, state policy, infrastructure, regional markets, and cultural developments across India.',
    topics: ['National', 'States', 'Infrastructure'],
    icon: IndianNewsEmblem,
  },
  {
    id: 'world-news',
    title: 'World News',
    description:
      'International diplomacy, global affairs, cross-border trade, and regional developments worldwide.',
    topics: ['Diplomacy', 'Global Trade', 'Summits'],
    icon: WorldNewsEmblem,
  },
];

export const CATEGORY_MAP = Object.fromEntries(
  NEWS_CATEGORIES.map((category) => [category.id, category])
);

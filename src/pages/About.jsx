import { CheckSquare, Info, Mail } from 'lucide-react';
import CTASection from '../components/CTASection';
import FeatureCard from '../components/FeatureCard';
import PageHeader from '../components/PageHeader';

export default function About() {
  return (
    <div>
      <PageHeader
        eyebrow="About SmartNews"
        title="Thoughtful News Curation, Built Around Your Interests"
        description="SmartNews is designed to replace noisy feeds with calm, structured newsletters tailored to the topics and schedule you choose."
      />

      <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16 lg:px-8">
        <section
          aria-labelledby="what-is-smartnews"
          className="grid grid-cols-1 gap-8 lg:grid-cols-3"
        >
          <FeatureCard
            icon={Info}
            title="What SmartNews Is"
            description="SmartNews is a personalized news subscription platform where readers choose their areas of interest, pick a delivery cadence, and receive focused briefings."
          />
          <FeatureCard
            icon={CheckSquare}
            title="Why Personalized News Matters"
            description="Staying informed shouldn't require checking dozens of websites or wading through clickbait. Selecting your own beats keeps your attention on signal over noise."
          />
          <FeatureCard
            icon={Mail}
            title="How Readers Benefit"
            description="Readers save time with concise summaries, control exactly how often updates arrive, and always have direct links back to original reporting."
          />
        </section>
      </div>

      <CTASection
        eyebrow="Start Reading Smarter"
        title="Build your personalized news subscription."
        description="Select your favorite news categories and delivery cadence to start receiving tailored briefings."
        secondaryLabel="Browse Latest News"
        secondaryTo="/news"
      />
    </div>
  );
}

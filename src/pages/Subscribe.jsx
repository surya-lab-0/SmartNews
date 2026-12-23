import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import ConfirmationScreen from '../components/ConfirmationScreen';
import PageHeader from '../components/PageHeader';
import SubscriptionForm from '../components/SubscriptionForm';
import { CATEGORY_MAP } from '../data/categories';
import { useSubscriptionForm } from '../hooks/useSubscriptionForm';

export default function Subscribe() {
  const [searchParams] = useSearchParams();
  const {
    values,
    errors,
    isSubmitting,
    submitError,
    confirmedSubscription,
    hasUnsavedInput,
    setFieldValue,
    handleFieldBlur,
    toggleCategory,
    selectFrequency,
    submitForm,
    reviewDetails,
    resetForm,
  } = useSubscriptionForm();

  useEffect(() => {
    const requestedCategory = searchParams.get('category');
    if (
      requestedCategory &&
      CATEGORY_MAP[requestedCategory] &&
      !values.categories.includes(requestedCategory)
    ) {
      toggleCategory(requestedCategory);
    }
    // Only evaluate when query param changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  useEffect(() => {
    if (!hasUnsavedInput) return undefined;
    const handleBeforeUnload = (event) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [hasUnsavedInput]);

  return (
    <div>
      <PageHeader
        eyebrow="Newsletter Registration"
        title="Start Your SmartNews Subscription"
        description="Create your subscriber account, choose your preferred news categories, and select a delivery schedule tailored to your reading routine."
      />

      <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
        {confirmedSubscription ? (
          <ConfirmationScreen
            confirmation={confirmedSubscription}
            onReviewDetails={reviewDetails}
          />
        ) : (
          <SubscriptionForm
            values={values}
            errors={errors}
            isSubmitting={isSubmitting}
            submitError={submitError}
            onFieldChange={setFieldValue}
            onFieldBlur={handleFieldBlur}
            onToggleCategory={toggleCategory}
            onSelectFrequency={selectFrequency}
            onSubmit={submitForm}
            onReset={resetForm}
          />
        )}
      </div>
    </div>
  );
}

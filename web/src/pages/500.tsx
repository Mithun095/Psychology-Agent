import { ErrorScreen } from '../components/ErrorScreen';

export default function ServerError() {
  return <ErrorScreen title="Something went wrong on our side">It isn’t anything you did. Please try again in a moment.</ErrorScreen>;
}

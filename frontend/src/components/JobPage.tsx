import { JobDetail } from "./Jobs";

export default function JobPage({ jobId }: { jobId: number }) {
  return <JobDetail jobId={jobId} />;
}

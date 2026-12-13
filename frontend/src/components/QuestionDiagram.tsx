import Image from "next/image";

export function QuestionDiagram({ src }: { src: string }) {
  return (
    <Image src={src} alt="题目示意图" width={440} height={285} unoptimized
      className="mx-auto mt-3 h-auto w-full max-w-md rounded-lg bg-white" />
  );
}

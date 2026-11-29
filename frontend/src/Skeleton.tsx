/*
 * Skeletons con la forma del contenido final. Sin shimmer: el movimiento no aporta
 * información y molesta con `prefers-reduced-motion`.
 */
export function Sk({ className = "" }: { className?: string }) {
  return <span className={"sk " + className} aria-hidden="true" />;
}

export function SkeletonRows({ n = 4 }: { n?: number }) {
  return (
    <div className="skRows" aria-hidden="true">
      {Array.from({ length: n }).map((_, i) => (
        <div className="skRow" key={i}>
          <Sk className="skAvatar" />
          <div className="skLines">
            <Sk className="w50" />
            <Sk className="w30" />
          </div>
          <div className="skLines skRight">
            <Sk className="w70" />
            <Sk className="w40" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function MoneySkeleton() {
  return (
    <>
      <div className="skPanel" aria-hidden="true">
        <Sk className="w25" />
        <Sk className="skBig" />
        <Sk className="w60" />
        <Sk className="w40" />
      </div>
      <div className="cards">
        {[0, 1, 2].map((i) => (
          <div className="skPanel" key={i} aria-hidden="true">
            <Sk className="w35" />
            <Sk className="w70" />
            <Sk className="w50" />
          </div>
        ))}
      </div>
    </>
  );
}

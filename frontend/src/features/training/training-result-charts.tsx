import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

type ChartPoint = Record<string, number>

const curveTooltipContentStyle = {
  backgroundColor: "var(--popover)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius)",
  boxShadow: "0 1px 3px color-mix(in oklab, var(--foreground) 8%, transparent)",
  color: "var(--popover-foreground)",
  fontFamily: "var(--font-sans)",
  fontSize: 13,
  padding: "10px 12px",
}

const curveTooltipLabelStyle = {
  color: "var(--popover-foreground)",
  fontSize: 12,
  fontWeight: 600,
  marginBottom: 5,
}

const curveTooltipItemStyle = {
  color: "var(--popover-foreground)",
  fontSize: 13,
  fontWeight: 600,
  paddingTop: 2,
  paddingBottom: 2,
}

export function TrainingResultCharts({
  roc,
  precisionRecall,
  actualPredicted,
  residuals,
}: {
  roc: ChartPoint[]
  precisionRecall: ChartPoint[]
  actualPredicted: ChartPoint[]
  residuals: ChartPoint[]
}) {
  return (
    <div className="space-y-4">
      {roc.length > 0 && (
        <CurveCard
          title="ROC curve"
          description="Test-set false-positive rate against true-positive rate."
          data={roc}
          xKey="false_positive_rate"
          yKey="true_positive_rate"
          xLabel="False positive rate"
          yLabel="True positive rate"
        />
      )}
      {precisionRecall.length > 0 && (
        <CurveCard
          title="Precision–recall curve"
          description="Test-set recall against precision."
          data={precisionRecall}
          xKey="recall"
          yKey="precision"
          xLabel="Recall"
          yLabel="Precision"
        />
      )}
      {actualPredicted.length > 0 && (
        <ScatterCurveCard
          title="Actual vs predicted"
          description="A bounded sample of held-out test predictions."
          data={actualPredicted}
          xKey="actual"
          yKey="predicted"
          xLabel="Actual"
          yLabel="Predicted"
        />
      )}
      {residuals.length > 0 && (
        <ScatterCurveCard
          title="Residuals vs predicted"
          description="Residuals are actual values minus predicted values."
          data={residuals}
          xKey="predicted"
          yKey="residual"
          xLabel="Predicted"
          yLabel="Residual"
        />
      )}
    </div>
  )
}

function CurveCard({
  title,
  description,
  data,
  xKey,
  yKey,
  xLabel,
  yLabel,
}: {
  title: string
  description: string
  data: ChartPoint[]
  xKey: string
  yKey: string
  xLabel: string
  yLabel: string
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="h-64 w-full" role="img" aria-label={title}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={data}
              margin={{ top: 8, right: 16, bottom: 16, left: 4 }}
            >
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis
                dataKey={xKey}
                type="number"
                name={xLabel}
                domain={[0, "auto"]}
                tick={{ fontSize: 11 }}
              />
              <YAxis
                dataKey={yKey}
                type="number"
                name={yLabel}
                tick={{ fontSize: 11 }}
              />
              <Tooltip
                contentStyle={curveTooltipContentStyle}
                itemStyle={curveTooltipItemStyle}
                labelStyle={curveTooltipLabelStyle}
                wrapperStyle={{ outline: "none", zIndex: 50 }}
                cursor={{
                  stroke: "var(--muted-foreground)",
                  strokeDasharray: "4 4",
                  strokeOpacity: 0.55,
                }}
                formatter={(value) =>
                  typeof value === "number" ? value.toFixed(3) : value
                }
              />
              <Line
                type="monotone"
                dataKey={yKey}
                stroke="var(--color-primary)"
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  )
}

function ScatterCurveCard({
  title,
  description,
  data,
  xKey,
  yKey,
  xLabel,
  yLabel,
}: {
  title: string
  description: string
  data: ChartPoint[]
  xKey: string
  yKey: string
  xLabel: string
  yLabel: string
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="h-64 w-full" role="img" aria-label={title}>
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart margin={{ top: 8, right: 16, bottom: 16, left: 4 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis
                dataKey={xKey}
                type="number"
                name={xLabel}
                tick={{ fontSize: 11 }}
              />
              <YAxis
                dataKey={yKey}
                type="number"
                name={yLabel}
                tick={{ fontSize: 11 }}
              />
              <Tooltip cursor={{ strokeDasharray: "3 3" }} />
              <Scatter
                data={data}
                fill="var(--color-primary)"
                isAnimationActive={false}
              />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  )
}

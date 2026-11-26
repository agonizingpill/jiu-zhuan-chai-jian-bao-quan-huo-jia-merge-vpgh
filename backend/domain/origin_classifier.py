"""按砖长和孔隙比识别有原签砖垛的来源。

这里使用标准化空间中的距离加权最近邻。训练数据包含 origin 非空的全部砖垛，
即使对应拆建凭单已经撤销放行也不排除；放行状态由入账流程另行检查。
"""
from __future__ import annotations

import math
from typing import Any, Iterable, Mapping, Optional, Sequence

FEATURES = ('length', 'perforation')
# 前两名来源的相对距离差小于 5% 时视为分不清；ABS 只吸收浮点等距误差。
AMBIGUOUS_ABS_MARGIN = 1e-9
AMBIGUOUS_REL_GAP = 0.05


def _number(row: Mapping[str, Any], key: str) -> float:
    value = row.get(key)
    if value is None and key == 'perforation':
        value = row.get('porosity', row.get('void_ratio'))
    if value is None and key == 'length':
        value = row.get('brick_length', row.get('length_mm'))
    return float(value)


def feature_vector(row: Mapping[str, Any]) -> list[float]:
    return [_number(row, key) for key in FEATURES]


def standardizer(rows: Sequence[Mapping[str, Any]]) -> tuple[list[float], list[float]]:
    if not rows:
        return [0.0, 0.0], [1.0, 1.0]
    width = len(FEATURES)
    means: list[float] = []
    scales: list[float] = []
    for j in range(width):
        values = [feature_vector(row)[j] for row in rows]
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        scale = math.sqrt(variance)
        means.append(mean)
        # 单一取值时不放大噪声。
        scales.append(scale if scale > 1e-12 else 1.0)
    return means, scales


def transform(row: Mapping[str, Any], means: Sequence[float], scales: Sequence[float]) -> list[float]:
    vector = feature_vector(row)
    return [(vector[j] - means[j]) / scales[j] for j in range(len(FEATURES))]


class OriginClassifier:
    """距离加权最近邻分类器，保留可审计的距离和候选排序。"""

    def __init__(self, samples: Sequence[Mapping[str, Any]]):
        self.samples = [dict(sample) for sample in samples if sample.get('origin') is not None]
        self.origins = sorted({str(sample['origin']) for sample in self.samples})
        self.means, self.scales = standardizer(self.samples)
        self.points: list[tuple[list[float], str, Mapping[str, Any]]] = []
        for sample in self.samples:
            self.points.append((transform(sample, self.means, self.scales), str(sample['origin']), sample))

    def fit(self, rows: Optional[Sequence[Mapping[str, Any]]] = None) -> 'OriginClassifier':
        # 兼容 sklearn 风格 API。
        if rows is not None:
            self.__init__(rows)  # type: ignore[misc]
        return self

    def _distances(self, target: Mapping[str, Any]) -> list[dict[str, Any]]:
        query = transform(target, self.means, self.scales)
        ranked = []
        for vector, origin, sample in self.points:
            distance = math.dist(query, vector)
            ranked.append({
                'origin': origin,
                'distance': distance,
                'code': sample.get('code'),
                'length': sample.get('length'),
                'perforation': sample.get('perforation'),
            })
        ranked.sort(key=lambda item: (item['distance'], str(item.get('code') or ''), item['origin']))
        return ranked

    def predict_detail(self, target: Mapping[str, Any]) -> dict[str, Any]:
        if not self.points:
            return {
                'origin': None,
                'ambiguous': True,
                'confident': False,
                'reason': 'no_labeled_samples',
                'candidates': [],
                'distances': {},
                'n_samples': 0,
                'origins': [],
            }

        nearest = self._distances(target)
        by_origin: dict[str, float] = {}
        nearest_sample: dict[str, dict[str, Any]] = {}
        for item in nearest:
            origin = item['origin']
            if origin not in by_origin:
                by_origin[origin] = float(item['distance'])
                nearest_sample[origin] = item

        candidates = [
            {'origin': origin, 'distance': distance, 'nearest_code': nearest_sample[origin].get('code')}
            for origin, distance in sorted(by_origin.items(), key=lambda pair: (pair[1], pair[0]))
        ]
        best = candidates[0]
        second = candidates[1] if len(candidates) > 1 else None

        ambiguous = False
        reason = 'clear'
        margin = None
        if second is not None:
            margin = float(second['distance']) - float(best['distance'])
            relative_gap = margin / max(float(second['distance']), 1e-12)
            # 绝对/相对间隔过小都表示孔形证据不足以在两个来源间抉择。
            ambiguous = margin <= AMBIGUOUS_ABS_MARGIN or relative_gap <= AMBIGUOUS_REL_GAP
            if ambiguous:
                reason = 'ambiguous_nearest_origins'
        elif len(self.origins) == 0:
            ambiguous = True
            reason = 'no_origins'

        # 简单可解释置信度：最近来源的逆距离权重占比。
        weights = {origin: 1.0 / (distance + 1e-9) for origin, distance in by_origin.items()}
        total = sum(weights.values())
        confidence = weights[best['origin']] / total if total else 0.0

        return {
            'origin': None if ambiguous else best['origin'],
            'ambiguous': ambiguous,
            'confident': not ambiguous,
            'reason': reason,
            'confidence': confidence,
            'margin': margin,
            'candidates': candidates,
            'distances': by_origin,
            'nearest': nearest[0] if nearest else None,
            'n_samples': len(self.samples),
            'origins': self.origins,
            'means': self.means,
            'scales': self.scales,
        }

    def predict(self, target: Mapping[str, Any] | Sequence[Sequence[float]]) -> Any:
        if isinstance(target, Mapping):
            return self.predict_detail(target)['origin']
        # 兼容二维数组批量预测。
        rows = [{'length': values[0], 'perforation': values[1]} for values in target]
        return [self.predict_detail(row)['origin'] for row in rows]


def train_origin_classifier(samples: Sequence[Mapping[str, Any]]) -> OriginClassifier:
    """用所有有原签且 origin 非空的垛训练。"""
    return OriginClassifier(samples).fit()


# 常见命名别名。
fit_origin_classifier = train_origin_classifier


def classify_origin(
    samples: Sequence[Mapping[str, Any]] | OriginClassifier,
    target: Mapping[str, Any],
) -> dict[str, Any]:
    classifier = samples if isinstance(samples, OriginClassifier) else train_origin_classifier(samples)
    return classifier.predict_detail(target)


def predict_origin(samples: Sequence[Mapping[str, Any]], target: Mapping[str, Any]) -> dict[str, Any]:
    return classify_origin(samples, target)

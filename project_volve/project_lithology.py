# %% Загрузка данных
import lasio
import numpy as np
import matplotlib.pyplot as plt
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from catboost import CatBoostClassifier

las15 = lasio.read('wells/A15')
df15 = las15.df().replace(-999.25, np.nan).dropna()

las16 = lasio.read('wells/A16')
df16 = las16.df().replace(-999.25, np.nan).dropna()

las10 = lasio.read('wells/A10')
df10 = las10.df().replace(-999.25, np.nan).dropna()

# %% Обучаем на A15 и A16, проверяем на A10
cols = ['GAMMA', 'RESISTIVITY', 'PERM', 'POROSITY']
X15 = df15[cols].values.tolist()
X16 = df16[cols].values.tolist()
y15 = df15['LITH'].tolist()
y16 = df16['LITH'].tolist()

# Сначала строки A15, потом строки A16. Для ответов тот же порядок.
X_train = X15 + X16
y_train = y15 + y16
X_test = df10[cols].values
y_test = df10['LITH'].values
print('A15:', df15.shape)
print('A16:', df16.shape)
print('A10:', df10.shape)
print('Точек для обучения:', len(X_train))
print('Точек для проверки:', len(X_test))

# %% Дерево решений
tree_model = DecisionTreeClassifier(
    max_depth=6,
    class_weight='balanced',
    random_state=42,
)
tree_model.fit(X_train, y_train)
y_pred_tree = tree_model.predict(X_test)

print(f"Accuracy: {accuracy_score(y_test, y_pred_tree):.4f}")
print(f"Macro-F1: {f1_score(y_test, y_pred_tree, average='macro'):.4f}")

# %% Случайный лес
forest_model = RandomForestClassifier(
    n_estimators=100,
    class_weight='balanced',
    random_state=42,
)
forest_model.fit(X_train, y_train)
y_pred_forest = forest_model.predict(X_test)

print(f"Accuracy: {accuracy_score(y_test, y_pred_forest):.4f}")
print(f"Macro-F1: {f1_score(y_test, y_pred_forest, average='macro'):.4f}")

# %% CatBoost
cat_model = CatBoostClassifier(
    iterations=300,
    depth=6,
    learning_rate=0.05,
    auto_class_weights='Balanced',
    random_seed=42,
    thread_count=1,
    verbose=False,
    allow_writing_files=False,
)
cat_model.fit(X_train, y_train)
y_pred_cat = cat_model.predict(X_test)

print(f"Accuracy: {accuracy_score(y_test, y_pred_cat):.4f}")
print(f"Macro-F1: {f1_score(y_test, y_pred_cat, average='macro'):.4f}")

# %% PyTorch: подготовка данных
import torch
from torch import nn

torch.manual_seed(42)
X_train_array = np.array(X_train)
mean = X_train_array.mean(axis=0)
std = X_train_array.std(axis=0)

X_train_scaled = (X_train_array - mean) / std
X_test_scaled = (X_test - mean) / std

X = torch.tensor(X_train_scaled, dtype=torch.float32)
y = torch.tensor(y_train, dtype=torch.long)
X10 = torch.tensor(X_test_scaled, dtype=torch.float32)

# %% Сеть: четыре признака на входе, четыре кода LITH на выходе
model = nn.Sequential(nn.Linear(4, 16), nn.ReLU(), nn.Linear(16, 4))
loss_fn = nn.CrossEntropyLoss()
optimizer = torch.optim.Adam(model.parameters(), lr=0.01)

for epoch in range(200):
    optimizer.zero_grad()
    scores = model(X)
    loss = loss_fn(scores, y)
    loss.backward()
    optimizer.step()

with torch.no_grad():
    y_pred_nn = model(X10).argmax(dim=1).numpy()
print(f"Accuracy: {accuracy_score(y_test, y_pred_nn):.4f}")
print(f"Macro-F1: {f1_score(y_test, y_pred_nn, labels=[1, 2, 3], average='macro'):.4f}")

# %% Насколько важна пористость?
for features in [['POROSITY'], ['GAMMA', 'RESISTIVITY', 'PERM']]:
    X15 = df15[features].values.tolist()
    X16 = df16[features].values.tolist()
    tree_model.fit(X15 + X16, y_train)
    y_pred = tree_model.predict(df10[features].values)
    print(features, f1_score(y_test, y_pred, labels=[1, 2, 3], average='macro'))

# %% Кандидат на коллектор по исходному коду LITH
# На A10 у кода 3 самая высокая медианная пористость и самый низкий ГК.
# Назначение кода и свойства коллектора требуют независимой проверки.
print(df10.groupby('LITH')[['GAMMA', 'RESISTIVITY', 'PERM', 'POROSITY']].median())

collector10 = df10['LITH'] == 3
pred_collector = y_pred_tree == 3

found = collector10 & pred_collector
missed = collector10 & ~pred_collector
false_alarm = ~collector10 & pred_collector

print('Точек с кодом 3:', collector10.sum())
print('Найдено:', found.sum())
print('Пропущено:', missed.sum())
print('Ложных срабатываний:', false_alarm.sum())

# %% Каротаж скважины A10
fig, (ax1, ax2, ax3) = plt.subplots(1, 3, sharey=True, figsize=(12, 8))
ax1.plot(df10['GAMMA'], df10.index, color='red')
ax2.plot(df10['RESISTIVITY'], df10.index, color='orange')
ax3.plot(df10['POROSITY'], df10.index, color='green')

# Отмечаем глубины, где исходный LITH и прогноз равны 3.
for ax in [ax1, ax2, ax3]:
    for depth in df10.index[found]:
        ax.axhspan(depth - 0.25, depth + 0.25, color='green', alpha=0.08)

fig.legend(
    [ax1.patches[0]],
    [f'Коллектор совпал (LITH = 3, {found.sum()} точек)'],
    loc='lower center',
)
fig.subplots_adjust(bottom=0.13)
ax1.invert_yaxis()
ax1.set_xlabel('Гамма-каротаж, gAPI')
ax1.set_ylabel('Глубина, м')
ax2.set_xlabel('Сопротивление, Ом·м')
ax3.set_xlabel('Пористость, м³/м³')

ax1.grid()
ax2.grid()
ax3.grid()
fig.suptitle('A10. Совпадения прогноза по LITH = 3')
plt.show()

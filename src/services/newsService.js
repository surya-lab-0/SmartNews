import apiClient from './api';

export async function listNews(params = {}) {
  const { data } = await apiClient.get('/news', { params });
  return data;
}

export async function getLatestNews(params = {}) {
  const { data } = await apiClient.get('/news/latest', { params });
  return data;
}

export async function getNewsCategories() {
  const { data } = await apiClient.get('/news/categories');
  return data;
}

export async function getArticleDetail(articleId) {
  const { data } = await apiClient.get(`/news/${articleId}`);
  return data;
}
